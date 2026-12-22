"""Persistent opportunity decisions. Never deliver in this release."""
import json
from collections import Counter
from statistics import median

from utils.opportunity import fresh, policy, issues
from utils.auction_outcomes import stage

LIVE_APPROVED = False
DEFAULT = dict(personal=True, resale=True, both=True, profit=10_000_000, roi=15,
               maximum=None, matches=10, minutes=15, quiet_start=None, quiet_end=None,
               digest=False, destination='private', equipment=None)


async def migrate(c):
    async with c.transaction():
        await c.execute('SELECT pg_advisory_xact_lock(810108)')
        if await c.fetchval('SELECT EXISTS(SELECT 1 FROM market_schema_version WHERE version=8)'):
            return
        await c.execute("""
            CREATE TABLE opportunity_alert(
                evaluation bigint PRIMARY KEY, owner_id bigint NOT NULL, fingerprint text NOT NULL,
                decided bigint NOT NULL, outcome text NOT NULL, result jsonb NOT NULL,
                delivery text NOT NULL DEFAULT 'silent'
            );
            CREATE INDEX alert_recent ON opportunity_alert(owner_id,decided DESC);
            CREATE INDEX alert_seen ON opportunity_alert(owner_id,fingerprint,decided DESC)
                WHERE outcome='would send';
            CREATE INDEX alert_expiry ON opportunity_alert(decided);
            INSERT INTO market_schema_version(version) VALUES(8);
        """)


def preferences(changes):
    p={**DEFAULT,**changes}
    if (p['profit']<DEFAULT['profit'] or p['roi']<15 or p['matches']<10
            or not 1<=p['minutes']<=1440 or (p['maximum'] is not None and p['maximum']<1)
            or p['destination'] not in ('private','off')):
        raise ValueError('Use stricter thresholds and a 1–1440 minute interval.')
    start,end=p['quiet_start'],p['quiet_end']
    if (start is None)!=(end is None) or (start is not None and not (0<=start<=23 and 0<=end<=23)):
        raise ValueError('Set both UTC hours, 0–23. Equal hours disable quiet time.')
    return p


def fingerprint(d):
    x=d['item']
    return f"uid/{x['uid']}" if x.get('uid') else f"{x['source']}/{x['identity']}"


def decide(d,p,now,prior=None,last=None):
    x=d['item']
    if not fresh(x,now) or x.get('conflict') or d['evidence'].get('conflict'):
        return 'stale or conflicting'
    status=stage(d,now)
    if status in ('early watch','awaiting check','over ceiling','no bid room'):
        return status
    if d['kind'] in ('manual','ineligible'):
        return d['kind']
    if p['destination']=='off' or not p[d['kind']]:
        return 'disabled'
    if (p['equipment'] and p['equipment'].casefold()!=x['name'].casefold()
            or p['maximum'] and x['price']>p['maximum']):
        return 'preference'
    if d['resale'] and (d['profit']<p['profit'] or d['profit']*100<d['capital']*p['roi']
                        or d['evidence']['matches']<p['matches']):
        return 'threshold'
    if prior:
        reduced=x['price']*100<=prior['item']['price']*95
        improved=d['resale'] and d['profit']>=(prior['profit'] or 0)+5_000_000
        if not reduced and not improved and (d['kind']==prior['kind'] or d['kind']!='both'):
            return 'duplicate'
    hour=now//3600%24
    start,end=p['quiet_start'],p['quiet_end']
    if start is not None and (hour-start)%24 < (end-start)%24:
        return 'quiet'
    if last is not None and now-last<p['minutes']*60:
        return 'rate limited'
    return 'would send'


async def plan(c,owner,revision,settings,items,now):
    """Reconcile current observations only. Reserve a digest or one private message."""
    p=preferences(settings.get('alerts',{}))
    async with c.transaction():
        if not await c.fetchval('SELECT pg_try_advisory_xact_lock($1)',owner):
            return []
        if owner and await c.fetchval('SELECT revision FROM equipment_profile WHERE owner_id=$1',owner)!=revision:
            return []
        rows=await c.fetch("""
            SELECT o.id,o.result,a.outcome,a.decided FROM opportunity o
            JOIN unnest($4::text[],$5::bigint[],$6::bigint[]) AS active(source,identity,stamp)
                USING(source,identity,stamp)
            LEFT JOIN opportunity_alert a ON a.evaluation=o.id
            WHERE o.owner_id=$1 AND o.revision=$2 AND o.evaluated>=$3
            ORDER BY o.id DESC LIMIT 1500
        """,owner,revision,now-1800,
            [k[0] for k in items],[k[1] for k in items],[x['stamp'] for x in items.values()],timeout=3)
        last=await c.fetchval("""
            SELECT max(decided) FROM opportunity_alert WHERE owner_id=$1 AND outcome='would send'
              AND NOT (result->'item'->>'source'='auction' AND
                       (result->'item'->>'ends')::bigint-decided>900)
        """,owner)
        selected=[]
        updates=[]
        candidates=[]
        for row in rows:
            d=json.loads(row['result'])
            x=d['item']
            if (items.get((x['source'],x['identity']))!=x or row['outcome']=='would send'
                    or d['policy']!=policy(settings.get('policy',{}))):
                continue
            candidates.append((row,d))
        seen=set()
        for row,d in sorted(candidates,key=lambda pair:pair[1]['item']['price']):
            key=fingerprint(d)
            decision=decide(d,p,now)
            if decision in ('would send','quiet'):
                old=await c.fetchval("""
                    SELECT result FROM opportunity_alert WHERE owner_id=$1 AND fingerprint=$2
                    AND outcome='would send'
                    AND NOT (result->'item'->>'source'='auction' AND
                         (result->'item'->>'ends')::bigint-decided>900)
                    ORDER BY decided DESC LIMIT 1
                """,owner,key)
                decision=decide(d,p,now,json.loads(old) if old else None,last)
                if key in seen:
                    decision='duplicate'
            if decision=='would send':
                selected.append(dict(d,id=row['id']))
                seen.add(key)
                if not p['digest'] or len(selected)>=2:
                    last=now
            if decision!=row['outcome']:
                updates.append((row['id'],owner,key,now,decision,row['result']))
        if updates:
            await c.executemany("""
                INSERT INTO opportunity_alert(evaluation,owner_id,fingerprint,decided,outcome,result)
                VALUES($1,$2,$3,$4,$5,$6)
                ON CONFLICT(evaluation) DO UPDATE SET outcome=excluded.outcome,
                    decided=excluded.decided,result=excluded.result || jsonb_build_object(
                        'first_decision',coalesce(opportunity_alert.result->'first_decision',
                            jsonb_build_object('at',opportunity_alert.decided,'outcome',opportunity_alert.outcome)))
                WHERE opportunity_alert.outcome<>'would send'
            """,updates)
        return selected


async def deliver(pool,owner,selected,send):
    if not LIVE_APPROVED or not owner or not selected:
        return
    try:
        await send(owner,selected)
        status='sent'
    except Exception:
        status='failed'
    from utils.auction_analysis import connection
    async with connection(pool) as c:
        await c.execute("""
        UPDATE opportunity_alert SET delivery=$1 WHERE owner_id=$2 AND evaluation=ANY($3::bigint[])
    """,status,owner,[x['id'] for x in selected])


def report(rows):
    outcomes=Counter()
    immediate,personal,resale,manual=set(),set(),set(),set()
    hits=[]
    listings, states, uids, eligible, publications = set(), set(), set(), set(), set()
    rejected=Counter()
    checks=changed=0
    for row in rows:
        d=json.loads(row['result'])
        x=d['item']
        key=(x['source'],x['identity'])
        listings.add(key)
        publications.add((*key,x['stamp']))
        changed+=int('first_decision' in d)
        states.add((*key,x['price']))
        if x.get('uid'):
            uids.add(x['uid'])
        checks+=row.get('rechecks') or 0
        if d['personal'] or d['resale']:
            eligible.add(key)
        status=stage(d,row['decided'])
        decision=row['outcome']
        if status=='early watch' and decision=='would send':
            decision='historical early'
        outcomes[decision]+=1
        if status=='immediate ask':
            immediate.add(key)
        if d['personal']:
            personal.add(key)
        if d['resale']:
            resale.add(key)
        if d['manual']:
            manual.add(key)
        if decision=='would send':
            hits.append(d)
        elif row['outcome']=='stale or conflicting':
            problems=issues(x,row['decided'])
            if d['evidence'].get('conflict'):
                problems.append('UID item mismatch')
            rejected.update(problems or ['earlier validity failure'])
        elif row['outcome'] in ('manual','ineligible'):
            rejected.update(d['reasons'])
    lines=[f"Silent · {len(hits)} would send / {len(rows)} decisions (latest 5000, 7 days)",
           f"Unique listings · immediate asks {len(immediate)} · personal {len(personal)} · resale {len(resale)} · manual {len(manual)}",
           f"{len(uids)} UIDs · {len(listings)} source listings · {len(eligible)} eligible at assessment",
           f"{len(publications)} publications by listing · {len(publications)-len(listings)} repeat snapshots · {changed} updated decisions",
           f"{len(states)} listing/price combinations · {len(rows)-len(states)} repeated prices · "
           f"{checks} additional same-publication evaluations since 0.4.3",
           ' · '.join(f'{k} {n}' for k,n in outcomes.items())]
    lines.append('Overlapping reasons · '+', '.join(f'{k} {n}' for k,n in rejected.most_common(12)))
    def band(d):
        price=d['item']['price']
        return ['under 50m','50–100m','100–200m','200m+'][sum(price>=v*10**6 for v in (50,100,200))]
    for name,fn in [('Strategy',lambda d:d['kind']),('Item',lambda d:d['item']['name']),
                    ('Bonuses',lambda d:' + '.join(b['title'] for b in d['item']['bonuses']) or 'none'),
                    ('Price',band),('Evidence',lambda d:d['evidence']['confidence']+'/'+d['evidence']['liquidity'])]:
        lines.append(name+' · '+', '.join(f'{k} {n}' for k,n in Counter(map(fn,hits)).most_common(6)))
    profits=[d['profit'] for d in hits if d['profit'] is not None]
    if profits:
        lines.append(f'Conditional at observed price min / median / max T${min(profits):,} / {median(profits):,.0f} / {max(profits):,}')
    lines.append('Shared watches only, 1500 population limit. Gaps and delayed publications possible.')
    return '\n'.join(lines)


async def weekly(c,owner,now):
    """Count latest retained decisions per publication, including repeated assessments only once."""
    rows=await c.fetch("""
        WITH recent AS (
            SELECT outcome,decided,result FROM opportunity_alert
            WHERE owner_id=$1 AND decided BETWEEN $2 AND $3
            ORDER BY decided DESC LIMIT 200000
        ), listings AS (
            SELECT result->'item'->>'source' AS source,result->'item'->>'identity' AS listing,
                   count(*) AS decisions,
                   bool_or(outcome='manual') AS manual,
                   bool_or(outcome='would send' AND (result->'item'->>'source'='market'
                     OR (result->'item'->>'ends')::bigint-decided BETWEEN 1 AND 900)) AS actionable,
                   count(*) FILTER(WHERE outcome='stale or conflicting') AS suppressed,
                   count(*) FILTER(WHERE outcome='duplicate') AS duplicates
            FROM recent GROUP BY 1,2
        )
        SELECT source,count(*) AS unique_listings,sum(decisions)::bigint AS decisions,
               count(*) FILTER(WHERE manual) AS manual,count(*) FILTER(WHERE actionable) AS actionable,
               sum(suppressed)::bigint AS suppressed,sum(duplicates)::bigint AS duplicates
        FROM listings GROUP BY source ORDER BY source
    """,owner,now-604800,now,timeout=4)
    total=sum(r['decisions'] for r in rows)
    scope='latest 200,000 only · cap reached' if total>=200000 else f'{total:,} decisions'
    lines=[f"Silent monitoring · rolling 7 days · {scope}"]
    for r in rows:
        lines.append(f"{r['source']} · {r['unique_listings']:,} distinct listings · {r['manual']:,} manual "
                     f"· {r['actionable']:,} actionable would-send listings\n"
                     f"{r['decisions']:,} decisions · {r['suppressed']:,} validity suppressions "
                     f"· {r['duplicates']:,} duplicates")
    return '\n'.join(lines+['Latest retained decisions by decision time. Rechecks can change outcomes. '
                             'Early bids excluded from would-sends. Use outcomes for confirmed closes.'])
