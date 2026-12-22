"""Bounded reads of existing public observations. No Torn requests."""
import asyncio
import json
import time

from utils.auction_analysis import connection
from utils.opportunity import assess, evidence, fresh, policy
from utils import trading_ledger
from utils.live_market import published
from utils.valuation import signature
from utils.valuation_queries import value_target
from utils import opportunity_alerts as alerts


async def migrate(c):
    async with c.transaction():
        await c.execute("SET LOCAL lock_timeout='500ms'")
        await c.execute('SELECT pg_advisory_xact_lock(810107)')
        versions = {r['version'] for r in await c.fetch('SELECT version FROM market_schema_version')}
        if 7 in versions:
            return
        if 6 not in versions:
            raise RuntimeError('Waiting for watches')
        await c.execute("""
            CREATE TABLE equipment_profile(
                owner_id bigint PRIMARY KEY, settings jsonb NOT NULL, revision bigint DEFAULT 1
            );
            CREATE TABLE opportunity(
                id bigserial PRIMARY KEY, owner_id bigint NOT NULL, source text NOT NULL,
                identity bigint NOT NULL, stamp bigint NOT NULL, evaluated bigint NOT NULL,
                revision bigint NOT NULL, result jsonb NOT NULL,
                UNIQUE(owner_id,source,identity,stamp,revision)
            );
            CREATE INDEX opportunity_history ON opportunity(owner_id,id DESC);
            CREATE INDEX opportunity_retention ON opportunity(evaluated);
            INSERT INTO market_schema_version VALUES(7);
        """)


async def profile(c,owner):
    row = await c.fetchrow('SELECT settings,revision FROM equipment_profile WHERE owner_id=$1',owner)
    return (json.loads(row['settings']),row['revision']) if row else ({},0)


async def edit(c,owner,change):
    async with c.transaction():
        await c.execute('SELECT pg_advisory_xact_lock($1)',owner)
        settings,_ = await profile(c,owner)
        change(settings)
        if any(len(settings.get(k,{}))>80 for k in ('owned','rules')):
            raise ValueError('Limit of 80 holdings and 80 rules.')
        await c.execute("""
            INSERT INTO equipment_profile(owner_id,settings) VALUES($1,$2)
            ON CONFLICT(owner_id) DO UPDATE SET settings=excluded.settings,
            revision=equipment_profile.revision+1
        """,owner,json.dumps(settings))


async def observations(c):
    rows = await c.fetch("""
        SELECT l.source,l.identity,l.data,l.stamp,s.error IS NOT NULL OR
               s.stamp IS DISTINCT FROM l.stamp AS incomplete
        FROM market_status l JOIN market_scan s USING(item_id,source)
        JOIN market_watch w USING(item_id)
        WHERE w.enabled AND l.status='observed'
        ORDER BY (s.error IS NULL AND s.stamp=l.stamp AND
            extract(epoch FROM now())-l.stamp BETWEEN 0 AND
            CASE WHEN l.source='auction' THEN 1800 ELSE 7200 END) DESC,
            l.stamp DESC,l.source,l.identity LIMIT 500
    """,timeout=3)
    items, uids = {}, {}
    for r in rows:
        x = dict(json.loads(r['data']),source=r['source'],identity=r['identity'],
                 stamp=r['stamp'],error=r['incomplete'])
        items[x['source'],x['identity']] = x
        if x.get('uid'):
            other = uids.setdefault(x['uid'],x)
            if (any(x.get(k) is not None and other.get(k) is not None and x[k]!=other[k]
                    for k in ('item_id','rarity','damage','accuracy','armour','quality'))
                    or signature(x)!=signature(other)):
                other['conflict']=x['conflict']=True
    return items


async def evaluate(c,x,now):
    v = await value_target(c,x,cutoff=now,exclude=x['identity'] if x['source']=='auction' else None)
    return evidence(v)


async def record(c,owner,revision,d):
    x = d['item']
    return await c.fetchval("""
        INSERT INTO opportunity(owner_id,source,identity,stamp,evaluated,revision,result)
        VALUES($1,$2,$3,$4,$5,$6,$7)
        ON CONFLICT(owner_id,source,identity,stamp,revision) DO UPDATE
          SET result=excluded.result || jsonb_build_object('rechecks',
                coalesce((opportunity.result->>'rechecks')::bigint,0)+1),
              evaluated=excluded.evaluated
          WHERE opportunity.evaluated<excluded.evaluated
        RETURNING id
    """,owner,x['source'],x['identity'],x['stamp'],d['evaluated'],revision,json.dumps(d))


async def current(c,owner,now):
    settings,rev = await profile(c,owner)
    if rev:
        await apply_balance(c,owner,settings)
    items = await observations(c)
    rows = await c.fetch("""
        SELECT id,result FROM opportunity WHERE owner_id=$1 AND revision=$2
        AND evaluated >= $3 ORDER BY id DESC LIMIT 1500
    """,owner if rev else 0,rev,now-1800,timeout=3)
    results = []
    for r in rows:
        d=json.loads(r['result'])
        x=d['item']
        if (items.get((x['source'],x['identity'])) == x and fresh(x,now)
                and d['policy']==policy(settings.get('policy',{}))):
            results.append(dict(d,id=r['id']))
    return results, len(items)


async def apply_balance(c,owner,settings):
    p=policy(settings.get('policy',{}))
    t=await trading_ledger.balance(c,owner,p['capital'],int(time.time()))
    if t['stock'] or t['committed'] or t['realised']<0 or t['unknown']:
        headroom=0 if t['unknown'] else max(0,t['available'])
        p['available']=min(p['available'],headroom) if p['available'] is not None else headroom
    settings['policy']=p


async def profiles(pool):
    yield 0, {}, 0  # Anonymous public baseline. Never a Discord destination.
    last=0
    while True:
        async with connection(pool) as c:
            batch=await c.fetch("""
                SELECT owner_id,settings,revision FROM equipment_profile
                WHERE owner_id>$1 ORDER BY owner_id LIMIT 25
            """,last)
        for r in batch:
            last=r['owner_id']
            settings=json.loads(r['settings'])
            async with connection(pool) as c:
                await apply_balance(c,last,settings)
            yield last,settings,r['revision']
        if len(batch)<25:
            break


async def cycle(pool,cache):
    async with connection(pool) as c:
        items=await observations(c)
        await c.execute("""DELETE FROM opportunity WHERE id IN
            (SELECT id FROM opportunity WHERE evaluated<$1 ORDER BY evaluated LIMIT 500)
        """,int(time.time())-30*86400)
    for key in cache.keys()-items.keys():
        del cache[key]
    for key,x in items.items():
        now=int(time.time())
        old=cache.get(key)
        if old and old[0]==x and now-old[1]<900:
            continue
        async with connection(pool) as c:
            ev=await evaluate(c,x,now)
        cache[key]=(x,now,ev)
        await asyncio.sleep(.15)
    async for owner,settings,rev in profiles(pool):
        async with connection(pool) as c:
            done = {(r['source'],r['identity'],r['stamp']):r['evaluated'] for r in await c.fetch("""
                SELECT source,identity,stamp,evaluated FROM opportunity
                WHERE owner_id=$1 AND revision=$2 AND result->'policy'=$3::jsonb ORDER BY id DESC LIMIT 1500
            """,owner,rev,json.dumps(policy(settings.get('policy',{}))))}
        for key,x in items.items():
            _,now,ev=cache[key]
            if done.get((*key,x['stamp']),0)>=now:
                continue
            d=assess(x,ev,settings,int(time.time()))
            async with connection(pool) as c:
                await record(c,owner,rev,d)


async def monitor(pool,send):
    async with connection(pool) as c:
        items=await observations(c)
        await c.execute("""DELETE FROM opportunity_alert WHERE evaluation IN
            (SELECT evaluation FROM opportunity_alert WHERE decided<$1 ORDER BY decided LIMIT 500)
        """,int(time.time())-30*86400)
    async for owner,settings,rev in profiles(pool):
        async with connection(pool) as c:
            selected=await alerts.plan(c,owner,rev,settings,items,int(time.time()))
        await alerts.deliver(pool,owner,selected,send)


async def run(pool,send):
    ready=False
    cache={}
    while True:
        try:
            if not ready:
                async with connection(pool) as c:
                    await migrate(c)
                    await alerts.migrate(c)
                    await trading_ledger.migrate(c)
                ready=True
            published.clear()
            await cycle(pool,cache)
            await monitor(pool,send)
        except Exception as exc:
            print(f'Opportunity scan delayed ({type(exc).__name__})')
        if not ready:
            await asyncio.sleep(10)
        else:
            # Coalesce nearby publications without waiting for the two-minute fallback.
            await asyncio.sleep(5)
            try:
                await asyncio.wait_for(published.wait(),115)
            except TimeoutError:
                pass
