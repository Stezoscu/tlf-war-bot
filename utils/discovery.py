"""Bounded cross-model discovery. Interactive reads never publish feed coverage."""
import asyncio
import time
from collections import Counter

from utils import auction_search as finder, opportunity_store as db, strategy
from utils.auction_analysis import connection
from utils.market_source import seller_name, equipment, fetch_page, BONUS_NAMES
from utils.opportunity import issues
from utils.valuation_queries import BONUSES, decode

SORT='priority ask bid bonus damage accuracy armour quality relative profit ending newest'.split()
TEXT='item category slot set bonus second rarity seller source confidence liquidity eligible sort'.split()
NUM='minimum upper second_min damage accuracy armour quality floor price ending age days'.split()


def parse(fields):
    q={k:str(fields[k]).strip() for k in TEXT+NUM if str(fields.get(k,'')).strip()}
    strategy.check(all(len(v)<=64 and v.isprintable() for v in q.values()),'Use short printable filters.')
    for k in NUM:
        if k in q:
            try:
                v=float(q[k].replace(',',''))
                if not 0<=v<=10**15 or k in ('floor','price','days') and not v.is_integer():
                    raise ValueError
                q[k]=int(v) if v.is_integer() else v
            except ValueError:
                raise ValueError('Check numeric filter '+k) from None
    for k,options in dict(category=strategy.CATEGORIES,slot=strategy.SLOTS,sort=SORT,
                          source=['auction','market','bazaar'],eligible=['personal','resale','research']).items():
        strategy.check(k not in q or q[k] in options,'Check '+k)
    strategy.check(q.get('floor',0)<=q.get('price',10**15) and q.get('minimum',0)<=q.get('upper',10**15)
                   and 1<=q.get('days',30)<=365,'Check ranges and days (1–365).')
    strategy.check(('bonus' in q or not {'minimum','upper'} & q.keys()) and
                   ('second' in q or 'second_min' not in q) and
                   ('second' not in q or q['second'].lower()!=q.get('bonus','').lower()),'Check bonus names.')
    return q


def basic(x,q):
    term=q.get('item','').casefold()
    return (not term or term in x['name'].casefold() or term in (str(x.get('item_id') or ''),str(x.get('uid') or ''))) and strategy.matches(x,q)


def accepts(r,q,now):
    x,e=r['x'],r['e']
    return (basic(x,q) and q.get('source',x['source'])==x['source']
        and ('seller' not in q or q['seller'].casefold()==(x.get('seller') or '').casefold())
        and q.get('floor',0)<=x['price']<=q.get('price',10**15)
        and ('ending' not in q or x.get('ends') and 0<x['ends']-now<=60*q['ending'])
        and ('age' not in q or 0<=now-x['stamp']<=60*q['age'])
        and all(k not in q or q[k].lower()==str(e.get(k)).lower() for k in ('confidence','liquidity'))
        and ('eligible' not in q or r[q['eligible']]))


def order(r,q):
    x,d,e=r['x'],r['d'],r['e']
    key=q.get('sort','priority')
    if key=='priority':
        return (r['rank'],x.get('ends') or x['price'])
    if key in ('ask','bid'):
        return ((key=='bid')!=(x['source']=='auction'),x['price'])
    if key=='bonus':
        v=max((b['value'] for b in x['bonuses'] if b.get('value') is not None and
               ('bonus' not in q or b['title'].lower()==q['bonus'].lower())),default=None)
    elif key=='relative':
        v= -x['price']/e['fair'] if e.get('fair') else None
    elif key=='profit':
        v=d.get('profit') if e.get('supported') else None
    elif key=='ending':
        v= -x['ends'] if x.get('ends') else None
    else:
        v=x.get('stamp' if key=='newest' else key)
    return (v is None,-(v or 0))


def analyse(x,d,settings,now):
    e=d.get('evidence',{})
    plans=strategy.plans(x,settings)
    problems=issues(x,now)
    auction=x['source']=='auction'
    valid=not x.get('targeted') and not problems and not e.get('conflict') and x['price']>0
    def fits(cap):
        return bool(valid and cap and x['price']+int(auction)<=cap)
    legacy=d.get('personal') and fits(d.get('personal_limit'))
    personal=bool(legacy or any(fits(cap) for _,cap in plans))
    resale=bool(d.get('resale') and fits(d.get('ceiling')))
    near=auction and x['ends']-now<=900
    rank=(0 if not auction else 1 if near else 2) if personal or resale else 3
    label=['Ask · check availability','Closing soon','Early watch','Research only'][rank]
    return dict(x=x,d=d,e=e,plans=plans,personal=personal,resale=resale,research=rank==3,
                rank=rank,label=label,issues=problems)


async def population(c,owner,now,extra=()):
    settings,_=await db.profile(c,owner)
    items=await db.observations(c)
    decisions,_=await db.current(c,owner,now,snapshot=items)
    index={(d['item']['source'],d['item']['identity']):d for d in decisions}
    for x in extra:
        key=x['source'],x['identity']
        if key not in items or items[key]['stamp']<x['stamp']:
            items[key]=x
            index.pop(key,None)
    rows=[]
    for key,x in items.items():
        if x['source']=='auction':
            if x['ends']<=now:
                continue
            x=dict(x,seller=seller_name(x['id'],x['stamp']))
        rows.append(analyse(x,index.get(key,{}),settings,now))
    return rows


async def history(c,q,now):
    # Filter a bounded recent cohort before expanding bonuses.
    data=await c.fetch(f"""WITH recent AS MATERIALIZED (
        SELECT * FROM auction_facts WHERE sold AND ended BETWEEN $1 AND $2
        ORDER BY ended DESC,id DESC LIMIT 25000)
        SELECT f.*,{BONUSES} AS bonuses FROM recent f WHERE name IS NOT NULL AND item_id IS NOT NULL
        AND ($3='' OR position($3 in lower(name))>0 OR item_id::text=$3)
        AND ($4='' OR EXISTS(SELECT 1 FROM auction_bonus b WHERE b.auction_id=f.id AND lower(b.title)=$4))
        ORDER BY ended DESC,id DESC LIMIT 3000""",now-86400*q.get('days',30),now,
        q.get('item','').lower(),q.get('bonus','').lower(),timeout=3)
    return [x for x in map(decode,data) if basic(x,q)]


async def asks(item,bonus):
    async with finder.LOCK:
        key=('asks',item,bonus)
        now=time.monotonic()
        old=finder.CACHE.get(key)
        if old and now-old[0]<90:
            return old[1]
        if sum(now-t<60 for t in finder.REQUESTS)>=5 or sum(now-t<60 for t in finder.client.calls)>=23:
            return []
        finder.REQUESTS.append(now)
        flag=finder.live_scan.set(True)
        try:
            body=(await fetch_page('market',item,None,bonus))['itemmarket']
            stamp=body['cache_timestamp']
            if type(stamp)!=int or not 0<=time.time()-stamp<=7200:
                return []
            rows=[(equipment('market',item,x,body['item']),stamp) for x in body['listings'][:100]]
        except (finder.TornError,ValueError,KeyError,TypeError,AttributeError,TimeoutError):
            return []
        finally:
            finder.live_scan.reset(flag)
        if len(finder.CACHE)>=20:
            finder.CACHE.pop(next(iter(finder.CACHE)))
        finder.CACHE[key]=now,rows
        return rows


async def extend(pool,q):
    if q.get('source')=='bazaar':
        return []
    async with connection(pool) as c:
        cohort=await history(c,q,int(time.time())) if q.get('bonus') or q.get('item') else []
        watched={r['item_id'] for r in await c.fetch('SELECT item_id FROM market_watch WHERE enabled',timeout=1)}
    # Prefer the most frequent eligible model outside permanent coverage.
    ranked=Counter(x['item_id'] for x in cohort).most_common()
    models=sorted(ranked,key=lambda pair:pair[0] in watched)[:2]
    extra=[]
    async def collect():
        for item,_ in models:
            for source in ('market','auction'):
                if q.get('source',source)!=source:
                    continue
                bonus=BONUS_NAMES.get(q.get('bonus','').casefold())
                # As in the collector, named weapon filters are applied locally to Any.
                bonus='Any' if bonus and bonus not in ('All','Ranked') else None
                rows=await asks(item,bonus) if source=='market' else await finder.remote(item,None)
                for x,stamp in rows:
                    extra.append(dict(x,stamp=stamp,identity=x['id'],source=source,targeted=True))
        if q.get('source','auction')=='auction' and not q.get('item'):
            for x,stamp in await finder.remote(None,None):
                extra.append(dict(x,stamp=stamp,identity=x['id'],source='auction',targeted=True))
    try:
        await asyncio.wait_for(collect(),4)
    except TimeoutError:
        pass
    return extra
