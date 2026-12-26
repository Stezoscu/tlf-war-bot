"""Bounded reads of existing public observations. No Torn requests."""
import asyncio
import json
import time

from utils.auction_analysis import connection
from utils.opportunity import assess, evidence, fresh, policy
from utils import trading_ledger
from utils.live_market import published
from utils.auction_outcomes import window, snapshot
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
    # A single cursor snapshot keeps cross-page identity checks consistent.
    items,uids={},{}
    count=0
    async with c.transaction():
        cursor=c.cursor("""
            SELECT l.source,l.identity,l.data,l.stamp,s.error IS NOT NULL OR
                   s.stamp IS DISTINCT FROM l.stamp AS incomplete
            FROM market_status l JOIN market_scan s USING(item_id,source)
            JOIN market_watch w USING(item_id)
            WHERE w.enabled AND l.status='observed'
            ORDER BY (s.error IS NULL AND s.stamp=l.stamp AND
                extract(epoch FROM now())-l.stamp BETWEEN 0 AND
                CASE WHEN l.source='auction' THEN 1800 ELSE 7200 END) DESC,
                l.stamp DESC,l.source,l.identity LIMIT 1501
        """,prefetch=250,timeout=3)
        async for r in cursor:
            count+=1
            if count>1500:
                raise ValueError('Shared population exceeds 1500. Pause expansion and review coverage.')
            x = dict(json.loads(r['data']),source=r['source'],identity=r['identity'],
                     stamp=r['stamp'],error=r['incomplete'])
            items[x['source'],x['identity']] = x
            if x.get('uid'):
                other = uids.setdefault(x['uid'],x)
                if (other.get('conflict') or any(x.get(k) is not None and other.get(k) is not None and x[k]!=other[k]
                        for k in ('item_id','rarity','damage','accuracy','armour','quality'))
                        or signature(x)!=signature(other)):
                    other['conflict']=x['conflict']=True
    for row in items.values():
        if row.get('uid') and uids[row['uid']].get('conflict'):
            row['conflict']=True
    return items


async def evaluate(c,x,now):
    v = await value_target(c,x,cutoff=now,exclude=x['identity'] if x['source']=='auction' else None)
    return evidence(v)


RECORD_SQL = """
        INSERT INTO opportunity(owner_id,source,identity,stamp,evaluated,revision,result)
        VALUES($1,$2,$3,$4,$5,$6,$7)
        ON CONFLICT(owner_id,source,identity,stamp,revision) DO UPDATE
          SET result=excluded.result || jsonb_build_object('rechecks',
                coalesce((opportunity.result->>'rechecks')::bigint,0)+1)
                || CASE WHEN excluded.source='auction' THEN jsonb_build_object('checks',
                   CASE WHEN jsonb_array_length(coalesce(opportunity.result->'checks','[]'::jsonb))>=32
                     THEN ((opportunity.result->'checks') - 1) || (excluded.result->'checks')
                     ELSE coalesce(opportunity.result->'checks','[]'::jsonb) || (excluded.result->'checks') END)
                   ELSE '{}'::jsonb END,
              evaluated=excluded.evaluated
          WHERE opportunity.evaluated<excluded.evaluated
        RETURNING id
    """


def record_args(owner,revision,d):
    x = d['item']
    if x['source']=='auction':
        check=snapshot(d)
        # Prospective evidence only, after all eligibility and notification decisions.
        if check['stage']!='unknown' and check['at']<check['ends']:
            from utils.manual_research import manual
            prediction=manual(x,{},check['at'],False)
            if prediction:
                check.update(predicted=prediction['value'],fit_cutoff=prediction['cutoff'])
        d=dict(d,checks=[check])
    return owner,x['source'],x['identity'],x['stamp'],d['evaluated'],revision,json.dumps(d)


async def record(c,owner,revision,d):
    return await c.fetchval(RECORD_SQL,*record_args(owner,revision,d))


async def current(c,owner,now,*,snapshot=None):
    settings,rev = await profile(c,owner)
    if rev:
        await apply_balance(c,owner,settings)
    items = await observations(c) if snapshot is None else snapshot
    rows = await c.fetch("""
        SELECT o.id,o.result FROM opportunity o JOIN market_status l USING(source,identity,stamp)
        WHERE l.status='observed' AND owner_id=$1 AND revision=$2
        AND evaluated >= $3 ORDER BY o.id DESC LIMIT 1500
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


BATCH = 64


def batch(items, cache, waiting, now):
    """FIFO reserve prevents continual new publications starving older work."""
    for state in (cache,waiting):
        for key in state.keys()-items.keys():
            del state[key]
    urgent=[]
    changed=[]
    publications=[]
    for key,x in items.items():
        old=cache.get(key)
        due=window(x,now) in ('15m','5m') and (
            not old or window(old[0],old[2]['valued_at'])!=window(x,now) or old[0]!=x)
        if due:
            urgent.append(key)
        if not due and old and old[0]==x and now-old[2]['valued_at']<900:
            waiting.pop(key,None)
            continue
        waiting.setdefault(key,None)
        if not old or dict(old[0],stamp=x["stamp"])!=x:
            changed.append(key)
        elif old[0]!=x:
            publications.append(key)
    fifo=list(waiting)
    return list(dict.fromkeys(fifo[:BATCH//4]+urgent+changed+publications+fifo))[:BATCH]


def reusable(old,x,now):
    if not old or now-old[2]['valued_at']>=900:
        return False
    prior=old[0]
    # A new publication alone need not repeat comparable queries.
    return (window(prior,old[2]['valued_at'])==window(x,now)
            and fresh(prior,old[2]['valued_at']) and fresh(x,now)
            and dict(prior,stamp=x['stamp'])==x)


async def resume(c,items,cache,now):
    rows=await c.fetch("""
        SELECT o.result FROM opportunity o JOIN market_listing l
        USING(source,identity,stamp)
        WHERE owner_id=0 AND revision=0 AND evaluated>$1 AND l.observed AND NOT l.withdrawn
        ORDER BY evaluated DESC LIMIT 1500
    """,now-900,timeout=3)
    for r in rows:
        d=json.loads(r['result'])
        x,ev=d['item'],d['evidence']
        key=x['source'],x['identity']
        if items.get(key)==x and 0<=now-ev.get('valued_at',0)<900:
            cache[key]=(x,d['evaluated'],ev)


def peak_kib():
    try:
        import resource
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    except ImportError:
        return 0


async def cycle(pool,cache,waiting=None):
    start=time.monotonic()
    if waiting is None:
        waiting={}
    async with connection(pool) as c:
        items=await observations(c)
        if not cache:
            await resume(c,items,cache,int(time.time()))
        await c.execute("""DELETE FROM opportunity WHERE id IN
            (SELECT id FROM opportunity WHERE evaluated<$1 ORDER BY evaluated LIMIT 500)
        """,int(time.time())-30*86400)
    work=batch(items,cache,waiting,int(time.time()))
    valued=writes=0
    for key in work:
        x=items[key]
        now=int(time.time())
        old=cache.get(key)
        if reusable(old,x,now):
            ev=old[2]
        else:
            try:
                async with connection(pool) as c:
                    ev=dict(await evaluate(c,x,now),valued_at=now)
            except (ValueError, TypeError, ArithmeticError) as exc:
                # Yield this position to older pending work on a malformed target.
                waiting.pop(key,None)
                cache.pop(key,None)
                print(f"Opportunity target skipped ({type(exc).__name__})")
                continue
            valued+=1
            await asyncio.sleep(.15)
        cache[key]=(x,now,ev)
        waiting.pop(key,None)
    async for owner,settings,rev in profiles(pool):
        async with connection(pool) as c:
            done = {(r['source'],r['identity'],r['stamp']):r['evaluated'] for r in await c.fetch("""
                SELECT o.source,o.identity,o.stamp,o.evaluated FROM opportunity o
                JOIN market_status l USING(source,identity,stamp)
                WHERE owner_id=$1 AND revision=$2 AND l.status='observed'
                  AND result->'policy'=$3::jsonb ORDER BY o.id DESC LIMIT 1500
            """,owner,rev,json.dumps(policy(settings.get('policy',{}))),timeout=4)}
        pending=[]
        for key in sorted(items,key=lambda k: cache[k][1] if k in cache else 0):
            x=items[key]
            if key not in cache or cache[key][0]!=x or key in waiting:
                continue
            _,now,ev=cache[key]
            if done.get((*key,x['stamp']),0)>=now:
                continue
            if len(pending)>=BATCH:
                break
            d=assess(x,ev,settings,int(time.time()))
            pending.append(record_args(owner,rev,d))
        if pending:
            # One atomic batch per profile. A failed write leaves every entry eligible for retry.
            async with connection(pool) as c:
                await c.executemany(RECORD_SQL,pending,timeout=4)
            writes+=len(pending)
    print(f"Evaluation population={len(items)} backlog={len(waiting)} valued={valued} "
          f"writes={writes} ms={int(1000*(time.monotonic()-start))} peak_kib={peak_kib()}",flush=True)
    return bool(waiting or writes>=BATCH)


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
    waiting={}
    while True:
        more=False
        try:
            if not ready:
                async with connection(pool) as c:
                    await migrate(c)
                    await alerts.migrate(c)
                    await trading_ledger.migrate(c)
                ready=True
            published.clear()
            more=await cycle(pool,cache,waiting)
            await monitor(pool,send)
        except Exception as exc:
            print(f'Opportunity scan delayed ({type(exc).__name__})')
            if isinstance(exc,TimeoutError):
                await asyncio.sleep(10)
                continue
        if not ready:
            await asyncio.sleep(10)
        else:
            # Coalesce nearby publications without waiting for the two-minute fallback.
            await asyncio.sleep(5)
            if more:
                continue
            try:
                now=int(time.time())
                boundaries=(x['ends']-offset-now for x,_,ev in cache.values()
                            if x['source']=='auction' for offset in (900,300)
                            if x['ends']-offset>ev['valued_at'])
                delay=max(1,min(115,min(boundaries,default=115)))
                await asyncio.wait_for(published.wait(),delay)
            except TimeoutError:
                pass
