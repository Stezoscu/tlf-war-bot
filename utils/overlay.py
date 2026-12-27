"""Private, paired visible-listing sessions. No provider transport."""
import asyncio
from utils.overlay_devices import Devices, digest
import json
import time
from collections import deque, OrderedDict
from pathlib import Path

from aiohttp import web
from asyncpg import QueryCanceledError

from utils import auction_watch as watches, opportunity_store as db, discovery, strategy, market_actions
from utils.auction_analysis import connection
from utils.active_index import active
from utils.market_source import seller_name
from utils.coach_api import unique, require
from utils.overlay_match import Research, validate, match, clean_name, catalogue, locate, model_key
from utils.currency import convert
from utils.bid_guidance import guidance
from utils.manual_research import manual
from utils.valuation import signature
from utils.opportunity import assess, issues, personal as matches_personal, personal_limit
from utils.api import TornError

SCRIPT = Path(__file__).resolve().parents[1]/'tools'/'market-intelligence.user.js'
PATH = '/overlay/v1/'
_values = OrderedDict()


async def active_value(c,x,now):
    # Only public model evidence, never the owner's limits, decisions or tickets.
    if not x.get('origin'):
        return await db.evaluate(c,x,now)
    key=(x['identity'],x['stamp'])
    old=_values.get(key)
    if old and 0<=now-old[0]<90 and x==old[1]:
        return old[2]
    value=await db.evaluate(c,x,now)
    _values[key]=now,x,value
    while len(_values)>128:
        _values.popitem(last=False)
    return value


def classify(r,cap,invalid):
    if invalid:
        return 'grey','Insufficient evidence'
    if r['rank']==2:
        return 'amber','Worth researching'
    if r['personal']:
        return ('purple' if r['resale'] else 'blue'),'Personal acquisition match'
    if r['resale']:
        return 'green','Supported opportunity'
    if cap is not None and r['x']['price']+int(r['x']['source']=='auction')>cap:
        return 'red','Above supported ceiling'
    return 'amber','Worth researching'


def panel(x,row,decision,settings,now):
    bid = x['source']=='auction'
    price = row.get('price',x['price'])
    shown = dict(x,price=price)
    e = (decision or {}).get('evidence',{})
    d = assess(shown,e,settings,now) if e else {}
    r = discovery.analyse(shown,d,settings,now)
    caps = [limit for _,limit in r['plans'] if limit]
    # Check target eligibility independent of bid so an exceeded limit stays visible.
    legacy=matches_personal(dict(x,price=0),settings)[0]
    if legacy:
        bound=personal_limit(settings['rules'][x['name'].casefold()],settings)
        if bound:
            caps.append(bound)
    personal = max(caps,default=None)
    reasons = issues(x,now)
    blocked=bool(reasons or e.get('conflict'))
    complete=bool(signature(x) and x.get('rarity') and (x.get('armour') or
                  x.get('damage') and x.get('accuracy')))
    if bid and price<x['price'] or not bid and price!=x['price']:
        reasons.append('price conflict')
    if not e or e.get('conflict') or not e.get('fair'):
        reasons.append('insufficient evidence')
    if not row.get('price'):
        reasons.append('displayed price unverified')
    if not price:
        reasons.append('no price')
    limit = d.get('ceiling')
    tone,label = classify(r,limit,reasons)
    if bid and not blocked and e.get('fair') and reasons:
        label='Worth researching'
    result=dict(source=x['source'],id=x['identity'],uid=x.get('uid'),name=x['name'],
                category=strategy.category(x),bonuses=x['bonuses'],rarity=x.get('rarity'),
                stats={k:x.get(k) for k in ('damage','accuracy','armour','quality')},
                stamp=x['stamp'],cached=x['price'],ends=x.get('ends'),tone=tone,label=label,
                personal=bool(r['personal'] and not reasons),resale=bool(r['resale'] and not reasons),
                personal_match=bool(r['plans'] or legacy),personal_max=personal,ceiling=None if blocked or not bid and reasons else limit,
                fair=e.get('fair'),net=e.get('net') if e.get('supported') else None,
                profit=None if reasons or limit is None else d['profit'],
                roi=None if reasons or limit is None else d['roi'],
                confidence=e.get('confidence'),liquidity=e.get('liquidity'),count=e.get('matches'),
                reasons=reasons+list(e.get('rationale',[])),model=e.get('model'),
                packs=round(float(convert(price).packs),2))
    result['price_verified']=bool(row.get('price') and not blocked and
                                  (price>=x['price'] if bid else price==x['price']))
    if bid:
        result['bid_ready']=not blocked
        guidance(result,x,settings,complete=complete,blocked=blocked)
        if reasons and not blocked and r['personal'] and result['price_verified'] and personal:
            result.update(personal=True,tone='purple' if result['resale'] else 'blue',
                          label='Personal acquisition match')
    return result


async def prepare(pool,rows):
    """Plan from the database first, then release the shared DB slot before HTTP."""
    require(isinstance(rows,list) and 1<=len(rows)<=20)
    for row in rows:
        validate(row)
        # PDA image-only model. Resolve a catalogue label only within a fresh index.
        if row['source']=='auction' and 'item_id' in row and row['name']=='#'+str(row['item_id']):
            _, scope=active.scope(row['item_id'],int(time.time()))
            names={x.get('name') for x in scope.values()}
            if len(names)==1 and all(names):
                row['name']=names.pop()
                validate(row)
    now=int(time.time())
    requested=[]
    for r in rows:
        if r['source']!='auction' or not r.keys() & {'auction','uid','seller','seller_id','ends','approx'}:
            continue
        row=dict(r,name=clean_name(r['name']))
        if locate(active,row,{},now)[1]=='Attributes':
            requested.append(row)
    if not requested:
        return
    needed=set()
    async with connection(pool) as c:
        async with c.transaction(readonly=True):
            current=await db.observations(c)
            requested=[r for r in requested if locate(active,r,current,now)[1]=='Attributes']
            if not requested:
                return
            models=await catalogue(c)
            for row in requested:
                key=model_key(row['name'])
                candidates={m['item_id'] for m in models if model_key(m['name'])==key
                            and m['item_id']==row.get('item_id',m['item_id'])}
                if len(candidates)==1:
                    item=candidates.pop()
                    if active.attempts.get(item,0)<=now:
                        needed.add(item)
    for item in sorted(needed)[:2]:
        try:
            await active.target(item,missing=True)
        except (ValueError,TypeError,KeyError,AttributeError,TimeoutError,RuntimeError,TornError):
            continue


def identity_reason(row,candidates,kind,ready,now):
    """Report field groups only. Never relax matching to issue a ticket."""
    if kind!='Attributes':
        return kind
    if not ready:
        return 'index refreshing'
    if not any(x['source']=='auction' and x['name'].casefold()==row['name'].casefold()
               for x in candidates):
        return 'model absent or catalogue mismatch'
    for keys,label in [(('seller','seller_id'),'seller'),(('damage','accuracy','armour'),'stats'),
                       (('ends','approx'),'time'),(('quality','rarity','bonuses','complete'),'traits')]:
        if any(k in row for k in keys):
            reduced={k:v for k,v in row.items() if k not in keys}
            if match(reduced,candidates,now)[0]:
                return label+' mismatch'
    return 'no compatible record'


async def optional_read(c,deadline,operation):
    # Optional history must not abort the outer read transaction on timeout.
    remaining=deadline-time.monotonic()
    if remaining<=0:
        return None
    try:
        async with c.transaction():
            return await asyncio.wait_for(operation(),remaining)
    except (TimeoutError,QueryCanceledError):
        return None


def delivery_counts(rows):
    totals=dict(auctions=0,matched=0,valued=0,maximum=0,research=0,unsupported=0,unresolved=0,temporary=0)
    for row in rows:
        if row.get('source')!='auction':
            continue
        totals['auctions']+=1
        prediction=row.get('prediction') or {}
        totals['matched']+=int(bool(row.get('id')))
        totals['maximum']+=int(bool(row.get('ceiling') or row.get('manual_max') or
            prediction.get('maximum') or row.get('manual_range') or row.get('personal_max')))
        if row.get('fair') or prediction.get('value'):
            totals['valued']+=1
        elif row.get('temporary') or row.get('retry_index'):
            totals['temporary']+=1
        elif row.get('range') or (row.get('research') or {}).get('examples'):
            totals['research']+=1
        elif not row.get('id'):
            totals['unresolved']+=1
        else:
            totals['unsupported']+=1
    return totals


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
    research = Research(settings,active.stamp)
    extra = {}
    deadline=time.monotonic()+3.0
    for row in rows:
        row=dict(row,name=clean_name(row['name']))
        source = row['source']
        x,kind,info=locate(active,row,items,now)
        if not x or kind not in ('Verified','Identified'):
            if kind=='Identity conflict':
                data=dict(label=kind)
            elif source=='auction':
                data=await optional_read(c,deadline,lambda:research.estimate(c,row,now))
                if data is None:
                    data=dict(label='Assessment temporarily unavailable',temporary=True)
            else:
                data=await research.estimate(c,row,now)
            stage={2:4,3:5,4:5,5:6}.get(data.get('level'),7)
            if source=='auction':
                if kind!='Attributes':
                    data.pop('prediction',None)
                elif data.get('prediction'):
                    stage=4
                ready=bool(active.scope(None,now)[0])
                if data.get('item_id') and info.get('catalogue_status')=='absent from active observations':
                    info['catalogue_status']='historical model only'
                data.update(info)
                data['identity_reason']=identity_reason(row,active.candidates(row,items,now),kind,ready,now)
                if info.get('catalogue_status') in ('catalogue conflict','ambiguous'):
                    data['identity_reason']=info['catalogue_status']
                data['retry_index']=not ready and kind=='Attributes' and bool(
                    row.keys() & {'seller','seller_id','auction','uid','ends','approx'})
            results.append(dict(data,source=source,match=kind,stage=stage))
            continue
        key = source,x['identity']
        decision = None if x.get('origin') else index.get(key)
        if not decision and not issues(x,now):
            if key not in extra and len(extra)<6:
                if source=='auction':
                    value=await optional_read(c,deadline,lambda:active_value(c,x,now))
                else:
                    value=await active_value(c,x,now)
                extra[key] = dict(evidence=value) if value else None
            decision = extra.get(key)
        result = panel(x,row,decision,settings,now)
        result.update(info)
        if source=='auction':
            if key in extra and not decision:
                result['temporary']=True
            # Independent of sales confidence, liquidity, watch state and any ceiling.
            if not issues(x,now) and not (decision or {}).get('evidence',{}).get('conflict'):
                try:
                    result['prediction']=manual(x,settings,now,result['price_verified'])
                except (OSError,ValueError,KeyError):
                    result['temporary']=True
        origin=x.get('origin','database')
        result.update(match=kind,item_id=x.get('item_id'),level=1,origin=origin,
                      stage=1 if kind=='Verified' else 3 if origin=='targeted' else 2)
        observed={k:x[k] for k in ('source','name','category','subtype','item_id','bonuses','rarity',
                                   'damage','accuracy','armour','quality') if x.get(k) is not None}
        observed['complete']=bool(signature(x))
        if source=='auction':
            observed['auction']=x['identity']
        if not result['fair']:
            def lookup():
                return research.estimate(c,observed,now,range_only=True)
            fallback=await optional_read(c,deadline,lookup) if source=='auction' else await lookup()
            if fallback is None:
                fallback=dict(label='Historical research temporarily unavailable')
                result['temporary']=True
            result['research']=fallback.get('research')
            meta=(decision or {}).get('evidence',{})
            if result['research'] and meta:
                result['research']=dict(result['research'],effective=meta.get('effective'),
                                        minimum=research.policy.minimum)
            if fallback.get('range'):
                result.update({k:fallback[k] for k in ('level','range','count','basis')})
                if not issues(x,now) and not (decision or {}).get('evidence',{}).get('conflict') and fallback.get('manual_range'):
                    result.update({k:fallback[k] for k in ('manual_range','peer_count','peer_prices','binding')})
                    if not result['personal']:
                        result.update(label='Worth researching',tone='amber')
                result['reasons'].extend(fallback['reasons'][1:])
            else:
                result['reasons'].append(fallback['label'])
        elif result['ceiling'] is None and decision:
            result['restriction']=decision['evidence'].get('restriction') or ' · '.join(result['reasons'])
            if result['restriction'] and result['restriction'] not in result['reasons']:
                result['reasons'].append(result['restriction'])
        if source=='auction':
            if result['fair']:
                result['research']=await optional_read(c,deadline,lambda:research.details(c,observed,x['item_id'],now))
                if result['research'] is None and observed.get('bonuses'):
                    result['temporary']=True
            details=result.get('research')
            if details and not result['fair']:
                result['standard_count']=(decision or {}).get('evidence',{}).get('matches')
                # Context only. Never feed comparisons back into assessment or watch policy.
                if (result['price_verified'] and details['recent_units']>=2 and
                        row['price']*5<=details['recent_floor']*4):
                    result['below_peers']=round(100*(1-row['price']/details['recent_floor']),1)
            result['seller']=seller_name(x['identity'],x['stamp'])
            w = watched.get(x['identity'])
            prior = {k:w[k] for k in watches.PREFS} if w else None
            result['watch'] = {k:v for k,v in prior.items() if k!='notes'} if prior else None
            if (w or not issues(x,now)) and x['ends']>now and not await watches.completed(c,x['id']):
                result['ticket'] = market_actions.ticket(owner,'overlay',(x,prior,row))
        results.append(result)
    return results


async def change(c,owner,body,now):
    require(body.get('confirm') is True and isinstance(body.get('ticket'),str))
    key = body['ticket']
    x,prior,row = market_actions.read(owner,'overlay',key)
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
        items=await db.observations(c)
        current,kind,_=locate(active,row,items,now)
        require(kind in ('Verified','Identified'))
        require(current==x and not issues(x,now) and not await watches.completed(c,x['id']))
    else:
        require(set(body)=={'ticket','action','confirm'})
    market_actions.CHOICES.pop(key,None)
    fields['ticket']=market_actions.ticket(owner,'watch',(x,prior))
    await market_actions.run(c,owner,fields,now)
    return {'saved':True}


class Overlay(Devices):
    def __init__(self, dashboard):
        self.dashboard=dashboard
        super().__init__()
        self.usage={}
        self.calls=deque()
        self.lock=asyncio.Lock()
        dashboard.app.router.add_post(PATH+'{op:pair|status|logout|assess|watch}',self.handle)
        dashboard.app.router.add_get('/market-intelligence.user.js',self.install)

    async def install(self,r):
        if not self.accept(r):
            return web.Response(status=403)
        return web.Response(text=SCRIPT.read_text('utf8'),charset='utf-8',content_type='application/javascript',
                            headers={'Cache-Control':'no-cache','X-Content-Type-Options':'nosniff'})

    def accept(self,r):
        return (self.dashboard.ready and r.headers.getall('Host',[])==[self.dashboard.domain]
                and r.headers.getall('X-Forwarded-Proto',[])==['https'] and not r.query_string)

    async def handle(self,r):
        started=time.monotonic()
        failure='none'
        try:
            status,data=await asyncio.wait_for(self.dispatch(r),7)
        except (ValueError,TypeError,KeyError,RecursionError,web.HTTPException):
            status,data=400,{'error':'Invalid or expired selection. Refresh first.'}
        except Exception as exc:
            failure=type(exc).__name__
            status,data=503,{'error':'Unavailable. Check watches before retrying.'}
        if r.match_info['op']=='assess':
            rows=data.get('rows',[])
            metrics=' '.join(f'{key}={count}' for key,count in delivery_counts(rows).items())
            print(f"Overlay assess status={status} ms={round(1000*(time.monotonic()-started))} "
                  f"rows={len(rows)} verified={sum(bool(x.get('id')) for x in rows)} "
                  f"predictions={sum(bool(x.get('prediction')) for x in rows)} "
                  f"index_age={int(time.time()-active.stamp) if active.stamp else -1} failure={failure} {metrics}",flush=True)
        return web.json_response(data,status=status,headers={'Cache-Control':'private, no-store',
                                  'X-Content-Type-Options':'nosniff'})

    async def dispatch(self,r):
        h=r.headers
        if (not self.accept(r) or any(k in h for k in ('Cookie','Transfer-Encoding','Content-Encoding'))
                or r.content_type!='application/json' or not 0<(r.content_length or 0)<=16000):
            return 403,{}
        auth=h.getall('Authorization',[])
        if len(auth)!=1 or not auth[0].startswith('Overlay '):
            return 401,{}
        key=digest(auth[0][8:])
        op=r.match_info['op']
        body=json.loads((await r.read()).decode(),object_pairs_hook=unique)
        require(isinstance(body,dict))
        if op in ('pair','status','logout'):
            require(not body)
        grant,detail=self.authorize(key,op=='pair')
        if not grant:
            return 401,{'error':detail}
        owner=grant['owner']
        if op=='logout':
            self.revoke(owner,grant['device'])
            return 200,dict(saved=True)
        if op in ('pair','status'):
            # The signed-in 0.13.2 desktop checks this legacy field for exact equality.
            info=dict(api=1,script='0.13.2',compatible=['0.13.2','0.13.3','0.13.4','0.13.5','0.13.6','0.13.7','0.13.8'],
                      account=str(owner)[-4:],device=grant['device'],expires=grant['expires'])
            if op=='pair':
                info['token']=detail
            return 200,info
        self.usage={o:q for o,q in self.usage.items() if q and q[-1]>time.monotonic()-60}
        calls=self.usage.setdefault(owner,deque())
        for q,maximum in ((calls,12),(self.calls,36)):
            while q and q[0]<=time.monotonic()-60:
                q.popleft()
            if len(q)>=maximum or self.lock.locked():
                return 429,{}
        calls.append(time.monotonic())
        self.calls.append(time.monotonic())
        read=r.match_info['op']=='assess'
        async with self.lock:
            if read:
                require(set(body)=={'rows'})
                try:
                    await asyncio.wait_for(prepare(self.dashboard.pool,body['rows']),2.3)
                except TimeoutError:
                    pass
            async with connection(self.dashboard.pool) as c:
                async with c.transaction(readonly=read,isolation='repeatable_read' if read else 'read_committed'):
                    await c.execute("SET LOCAL statement_timeout='3s'")
                    require(self.authorize(key)[0] is not None)
                    now=int(time.time())
                    if read:
                        require(set(body)=={'rows'})
                        data=dict(rows=await batch(c,owner,body['rows'],now),as_of=now)
                    else:
                        data=await change(c,owner,body,now)
                    require(self.authorize(key)[0] is not None)
        return 200,data
