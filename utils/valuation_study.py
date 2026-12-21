"""Aggregate-only retrospective evaluation. Requires an authorised read-only connection."""
import asyncio
from collections import Counter, defaultdict
from dataclasses import replace
from statistics import mean, median

from utils.valuation import Policy, estimate, signature
from utils.valuation_backtest import metrics
from utils.valuation_queries import BONUSES, candidates, decode

# Reporting only. Slot lists from https://wiki.torn.com/wiki/Weapon
PRIMARY = ["9mm uzi",
    "ak-47",
    "ak74u",
    "armalite m-15a4",
    "benelli m1 tactical",
    "benelli m4 super",
    "bushmaster carbon 15",
    "dual bushmasters",
    "dual mp5s",
    "dual p90s",
    "dual tmps",
    "dual uzis",
    "egg propelled launcher",
    "enfield sa-80",
    "gold plated ak-47",
    "heckler & koch sl8",
    "ithaca 37",
    "jackhammer",
    "m16 a2 rifle",
    "m249 saw",
    "m4a1 colt carbine",
    "mag 7",
    "minigun",
    "mp 40",
    "mp5 navy",
    "negev ng-5",
    "neutrilux 2000",
    "nock gun",
    "p90",
    "pkm",
    "prototype",
    "rheinmetall mg 3",
    "sawed-off shotgun",
    "sig 550",
    "sig 552",
    "sks carbine",
    "snow cannon",
    "steyr aug",
    "stoner 96",
    "tavor tar-21",
    "thompson",
    "vektor cr-21",
    "xm8 rifle"]
SECONDARY = ["type 98 anti tank",
    "beretta 92fs",
    "beretta m9",
    "beretta pico",
    "blowgun",
    "blunderbuss",
    "bt mp9",
    "china lake",
    "cobra derringer",
    "crossbow",
    "desert eagle",
    "dual 92g berettas",
    "fiveseven",
    "flamethrower",
    "flare gun",
    "glock 17",
    "harpoon",
    "homemade pocket shotgun",
    "lorcin 380",
    "luger",
    "magnum",
    "milkor mgl",
    "mp5k",
    "pink mac-10",
    "qsz-92",
    "raven mp25",
    "rpg launcher",
    "ruger 57",
    "s&w m29",
    "s&w revolver",
    "skorpion",
    "slingshot",
    "smaw launcher",
    "springfield 1911",
    "taser",
    "taurus",
    "tmp",
    "tranquilizer gun",
    "usp"]

PERIODS = {'development': (1733011200,1764547200,800),
           'holdout': (1764547200,1797811200,1000)}
FOCUS = ('benelli','type 98','warlord','stricken','vanguard','delta','marauder')


def slot(row):
    if row['category'].lower() in ('armor','armour'):
        return 'armour'
    if row['subtype'] in ('Slashing','Piercing','Clubbing'):
        return 'melee'
    name = (row['name'] or '').lower()
    if name in PRIMARY:
        return 'primary'
    if name in SECONDARY:
        return 'secondary'
    return 'unmapped'


def study_metrics(pairs):
    """Percentages use valued rows only except for coverage. Strict tail boundaries."""
    out = metrics(pairs)
    valued = [(t['price'],v) for t,v in pairs if v.value is not None]
    if not valued:
        return out
    errors = [100*(v.value-actual)/actual for actual,v in valued]
    def pct(flags):
        return round(100*mean(flags),2)
    for threshold in (10,20,30):
        out['within'+str(threshold)] = pct(abs(x)<=threshold for x in errors)
    for threshold in (15,25):
        out['over'+str(threshold)] = pct(x>threshold for x in errors)
        out['under'+str(threshold)] = pct(x< -threshold for x in errors)
    if all(v.lower is not None for _,v in valued):
        out['below_lower'] = pct(price<v.lower for price,v in valued)
        out['above_upper'] = pct(price>v.upper for price,v in valued)
        out['median_lower_error'] = round(median(100*(v.lower-p)/p for p,v in valued),2)
    else:
        out.pop('range_coverage_pct',None)
    return out


def cohorts(row,result,prior):
    n = len(result.matches)
    yield 'slot/'+slot(row)
    yield 'rarity/'+row['rarity'].lower()
    yield 'bonuses/'+str(len(row['bonuses']))
    yield 'prior/'+('yes' if prior else 'no')
    yield 'sales/'+('0-4' if n<5 else '5-9' if n<10 else '10-29' if n<30 else '30+')
    yield 'price/'+('under100m' if row['price']<100000000 else
                    '100m-1bn' if row['price']<1000000000 else '1bn+')
    yield 'tier/'+str(result.tier)
    for key in FOCUS:
        if key in (row['name'] or '').casefold() or key in {x for x,_ in signature(row)}:
            yield 'focus/'+key


async def sample(conn,period):
    start,end,n = PERIODS[period]
    return [decode(r) for r in await conn.fetch(f"""
        SELECT f.*,{BONUSES} AS bonuses FROM (
            SELECT * FROM auction_facts
            WHERE sold AND ended >= $1 AND ended < $2
              AND category IN ('Weapon','Armor','Armour')
              AND lower(rarity) IN ('yellow','orange','red')
            ORDER BY md5('sales-v1:'||id::text),id LIMIT $3
        ) f ORDER BY ended,id
    """,start,end,n,timeout=6)]


async def study(conn,period,targets=None):
    if await conn.fetchval('SHOW transaction_read_only')!='on':
        raise RuntimeError('Read-only connection required')
    rows = await sample(conn,period) if targets is None else targets
    if len(rows)>1000:
        raise ValueError('Too many targets')
    groups = defaultdict(list)
    freq = Counter(name for t in rows for name,_ in signature(t))
    for i,t in enumerate(rows):
        if i%40==0:
            busy = await conn.fetchval("""SELECT count(*) FROM pg_stat_activity
                WHERE datname=current_database() AND (state='active' OR wait_event_type='Lock')""")
            if busy>5:
                raise RuntimeError('Database busy')
            await asyncio.sleep(.12)
        async with conn.transaction(readonly=True):
            pool = await candidates(conn,t,t['ended'],Policy(),t['id'])
            prior = await conn.fetchrow("""SELECT price,ended FROM auction_facts
                WHERE sold AND uid=$1 AND item_id=$2 AND ended<$3 AND id<>$4
                ORDER BY ended DESC,id DESC LIMIT 1""",t['uid'],t['item_id'],t['ended'],t['id'],timeout=2)
        assert all(x['ended']<t['ended'] and x['id']!=t['id'] for x in pool)
        original = estimate(t,pool,t['ended'],exclude=t['id'],policy=Policy(half_life=120))
        result = estimate(t,pool,t['ended'],exclude=t['id'],policy=Policy(half_life=30))
        values = {'model':result,'recent':replace(result,value=result.baseline,lower=None,upper=None),
                  'original':original,'uid':replace(result,value=prior['price'] if prior else None,
                                           lower=None,upper=None)}
        if prior:
            peers = [x for x in pool if x['uid']!=t['uid']]
            peer_result = estimate(t,peers,t['ended'],exclude=t['id'],policy=Policy(half_life=30))
            if peer_result.value is not None:
                groups['paired/peers'].append((t,peer_result))
                groups['paired/uid'].append((t,values['uid']))
        labels = list(cohorts(t,result,prior))
        labels.append('frequency/'+('common' if any(freq[n]>=15 for n,_ in signature(t)) else 'other'))
        for k,v in values.items():
            groups[k].append((t,v))
            if all(x.value is not None for x in (result,original,values['recent'])) and k!='uid':
                groups['paired/'+k].append((t,v))
            v.matches = []
            v.uid_sales = []
        for label in labels:
            groups[label].append((t,result))
        await asyncio.sleep(.004)
    return {key:study_metrics(pairs) for key,pairs in groups.items()}


async def supplement(conn):
    start,end,n = PERIODS['holdout']
    rows=await conn.fetch(f"""
        WITH eligible AS MATERIALIZED (
            SELECT id,item_id,name,rarity,md5('sales-v1:'||id::text) AS hash
            FROM auction_facts WHERE sold AND ended>=$1 AND ended<$2
            AND category IN ('Weapon','Armor','Armour') AND lower(rarity) IN ('yellow','orange','red')
        ), omitted AS (SELECT id FROM eligible ORDER BY hash,id LIMIT $3),
        labels AS (
            SELECT id,CASE WHEN item_id=23 THEN 'benelli' WHEN item_id=240 THEN 'type'
                           ELSE split_part(lower(name),' ',1) END AS label
              FROM eligible WHERE item_id IN (23,240) OR lower(name) ~ '^(vanguard|marauder|delta) '
            UNION ALL SELECT id,lower(b.title) FROM eligible JOIN auction_bonus b ON b.auction_id=id
                WHERE lower(b.title) IN ('stricken','warlord')
            UNION ALL SELECT id,'red' FROM eligible WHERE lower(rarity)='red'
            UNION ALL SELECT id,'multi' FROM eligible JOIN auction_bonus b ON b.auction_id=id WHERE b.slot=2
        ), ranked AS (
            SELECT id,row_number() OVER(PARTITION BY label ORDER BY md5('extra:'||id::text),id) AS r
            FROM labels WHERE id NOT IN (SELECT id FROM omitted)
        )
        SELECT f.*,{BONUSES} AS bonuses FROM auction_facts f
        WHERE f.id IN (SELECT id FROM ranked WHERE r<=20) ORDER BY ended,id LIMIT 180
    """,start,end,n,timeout=6)
    return await study(conn,"holdout",[decode(r) for r in rows])
