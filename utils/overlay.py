"""Private, short-lived visible-listing sessions. No provider transport."""
import asyncio
import hashlib
import json
import secrets
import time
from collections import deque
from pathlib import Path

from aiohttp import web

from utils import auction_watch as watches, opportunity_store as db, discovery, strategy, market_actions
from utils.auction_analysis import connection
from utils.coach_api import unique, require
from utils.currency import convert
from utils.opportunity import assess, issues

SCRIPT = Path(__file__).resolve().parents[1]/'tools'/'market-intelligence.user.js'
PATH = '/overlay/v1/'


def digest(s):
    return hashlib.sha256(s.encode()).digest()


def validate(row):
    require(isinstance(row,dict) and set(row)<=set('source auction uid name price'.split()))
    require(row.get('source') in ('auction','market'))
    require(row.get('uid') or row.get('auction'))
    require(row['source']=='auction' or 'auction' not in row)
    for k in ('auction','uid','price'):
        if k in row:
            require(type(row[k]) is int and 0<row[k]<2**53)
    require(isinstance(row.get('name'),str) and 0<len(row['name'])<=100)


def classify(r,cap,invalid):
    if invalid:
        return 'grey','Unavailable'
    if r['rank']==2:
        return 'amber','Early watch'
    if r['personal'] and r['resale']:
        return 'purple','Both'
    if r['personal']:
        return 'blue','Personal'
    if r['resale']:
        return 'green','Resale'
    if cap and r['x']['price']+int(r['x']['source']=='auction')>cap:
        return 'red','Above limit'
    return 'amber','Review'


def panel(x,row,decision,settings,now):
    bid = x['source']=='auction'
    price = row.get('price',x['price'])
    shown = dict(x,price=price)
    e = (decision or {}).get('evidence',{})
    d = assess(shown,e,settings,now) if e else {}
    r = discovery.analyse(shown,d,settings,now)
    caps = [limit for _,limit in r['plans'] if limit]
    if d.get('personal_limit'):
        caps.append(d['personal_limit'])
    personal = max(caps,default=None)
    reasons = issues(x,now)
    if bid and price<x['price'] or not bid and price!=x['price']:
        reasons.append('price conflict')
    if not e or e.get('conflict') or not e.get('fair'):
        reasons.append('insufficient evidence')
    if not row.get('price'):
        reasons.append('displayed price unverified')
    if not price:
        reasons.append('no price')
    limit = d.get('ceiling')
    tone,label = classify(r,max(personal or 0,limit or 0),reasons)
    if not reasons and not (limit or r['personal'] or d.get('manual') or personal):
        tone,label = 'grey','Unsupported'
    return dict(source=x['source'],id=x['identity'],uid=x.get('uid'),name=x['name'],
                category=strategy.category(x),bonuses=x['bonuses'],rarity=x.get('rarity'),
                stats={k:x.get(k) for k in ('damage','accuracy','armour','quality')},
                stamp=x['stamp'],cached=x['price'],ends=x.get('ends'),tone=tone,label=label,
                personal=bool(r['personal'] and not reasons),resale=bool(r['resale'] and not reasons),
                personal_max=personal,ceiling=None if reasons else limit,
                fair=e.get('fair'),net=e.get('net') if e.get('supported') else None,
                profit=None if reasons or limit is None else d['profit'],
                roi=None if reasons or limit is None else d['roi'],
                confidence=e.get('confidence'),liquidity=e.get('liquidity'),count=e.get('matches'),
                reasons=reasons or e.get('rationale',[]),model=e.get('model'),
                packs=round(float(convert(price).packs),2))


async def batch(c,owner,rows,now):
    require(isinstance(rows,list) and 1<=len(rows)<=20)
    for row in rows:
        validate(row)
    items = await db.observations(c)
    decisions,_ = await db.current(c,owner,now,snapshot=items)
    index = {(d['item']['source'],d['item']['identity']):d for d in decisions}
    settings,_ = await db.profile(c,owner)
    await db.apply_balance(c,owner,settings)
    watched = {w['auction']:w for w in await watches.watches(c,owner)}
    results = []
    for row in rows:
        source = row['source']
        found = [x for x in items.values() if x['source']==source and
                 ('auction' not in row or x['identity']==row['auction']) and
                 ('uid' not in row or x.get('uid')==row['uid'])]
        if len(found)!=1 or found[0]['name'].casefold()!=row['name'].strip().casefold():
            results.append(None)
            continue
        x = found[0]
        result = panel(x,row,index.get((source,x['identity'])),settings,now)
        if source=='auction':
            w = watched.get(x['identity'])
            prior = {k:w[k] for k in watches.PREFS} if w else None
            result['watch'] = {k:v for k,v in prior.items() if k!='notes'} if prior else None
            if (w or not issues(x,now)) and x['ends']>now:
                result['ticket'] = market_actions.ticket(owner,'overlay',(x,prior))
        results.append(result)
    return results


async def change(c,owner,body,now):
    require(body.get('confirm') is True and isinstance(body.get('ticket'),str))
    key = body['ticket']
    x,prior = market_actions.read(owner,'overlay',key)
    action = body.get('action')
    require(action in (('amend','unwatch') if prior else ('register',)))
    fields = dict(action=action,confirm='yes')
    if action!='unwatch':
        require(set(body)=={'ticket','confirm','action','purpose','maximum','committed','bid','fifteen','five','ceiling'})
        require(body['purpose'] in watches.PURPOSES)
        fields['purpose']=body['purpose']
        for k in ('maximum','committed'):
            require(type(body[k]) is int and 0<=body[k]<=10**15)
            fields[k]=str(body[k])
        for k in ('bid','fifteen','five','ceiling'):
            require(type(body[k]) is bool)
            fields[k]='yes' if body[k] else 'no'
        current=(await db.observations(c)).get(('auction',x['identity']))
        require(current==x and not issues(x,now) and not await watches.completed(c,x['id']))
    else:
        require(set(body)=={'ticket','action','confirm'})
    market_actions.CHOICES.pop(key,None)
    fields['ticket']=market_actions.ticket(owner,'watch',(x,prior))
    await market_actions.run(c,owner,fields,now)
    return {'saved':True}


class Overlay:
    def __init__(self, dashboard):
        self.dashboard=dashboard
        self.tokens={}
        self.calls=deque()
        self.lock=asyncio.Lock()
        dashboard.app.router.add_post(PATH+'{op:assess|watch}',self.handle)
        dashboard.app.router.add_get('/market-intelligence.user.js',self.install)

    async def install(self,r):
        if not self.accept(r):
            return web.Response(status=403)
        return web.Response(body=SCRIPT.read_bytes(),content_type='application/javascript',
                            headers={'Cache-Control':'no-cache','X-Content-Type-Options':'nosniff'})

    def accept(self,r):
        return (self.dashboard.ready and r.headers.getall('Host',[])==[self.dashboard.domain]
                and r.headers.getall('X-Forwarded-Proto',[])==['https'] and not r.query_string)

    def revoke(self,owner):
        self.tokens={k:v for k,v in self.tokens.items() if v[0]!=owner and v[1]>time.monotonic()}

    def issue(self,owner):
        self.revoke(owner)
        require(len(self.tokens)<100)
        token=secrets.token_urlsafe(32)
        self.tokens[digest(token)]=(owner,time.monotonic()+1800,deque())
        return token

    async def handle(self,r):
        try:
            status,data=await asyncio.wait_for(self.dispatch(r),7)
        except (ValueError,TypeError,KeyError,RecursionError,web.HTTPException):
            status,data=400,{'error':'Invalid or expired selection. Refresh first.'}
        except Exception:
            status,data=503,{'error':'Unavailable. Check watches before retrying.'}
        return web.json_response(data,status=status,headers={'Cache-Control':'private, no-store',
                                  'X-Content-Type-Options':'nosniff'})

    async def dispatch(self,r):
        h=r.headers
        if (not self.accept(r) or any(k in h for k in ('Cookie','Transfer-Encoding','Content-Encoding'))
                or r.content_type!='application/json' or not 0<(r.content_length or 0)<=6000):
            return 403,{}
        auth=h.getall('Authorization',[])
        if len(auth)!=1 or not auth[0].startswith('Overlay '):
            return 401,{}
        key=digest(auth[0][8:])
        grant=self.tokens.get(key)
        if not grant or grant[1]<=time.monotonic():
            return 401,{}
        owner,expires,calls=grant
        for q,maximum in ((calls,12),(self.calls,36)):
            while q and q[0]<=time.monotonic()-60:
                q.popleft()
            if len(q)>=maximum or self.lock.locked():
                return 429,{}
        calls.append(time.monotonic())
        self.calls.append(time.monotonic())
        body=json.loads((await r.read()).decode(),object_pairs_hook=unique)
        require(isinstance(body,dict))
        read=r.match_info['op']=='assess'
        async with self.lock, connection(self.dashboard.pool) as c:
            async with c.transaction(readonly=read,isolation='repeatable_read' if read else 'read_committed'):
                await c.execute("SET LOCAL statement_timeout='3s'")
                require(self.tokens.get(key) is grant and expires>time.monotonic())
                now=int(time.time())
                if read:
                    require(set(body)=={'rows'})
                    data=dict(rows=await batch(c,owner,body['rows'],now),as_of=now)
                else:
                    data=await change(c,owner,body,now)
                require(self.tokens.get(key) is grant and expires>time.monotonic())
        return 200,data
