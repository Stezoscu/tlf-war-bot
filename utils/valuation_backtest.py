"""Run local chronological replay with python -m utils.valuation_backtest."""
import argparse
import asyncio
import json
import time
from collections import defaultdict
from dataclasses import asdict
from pathlib import Path
from statistics import mean, median, quantiles

from utils.auction_analysis import normalise
from utils.valuation import Policy, category, eligible, estimate, signature
from utils.valuation_queries import BONUSES, candidates, decode


def targets(records, now):
    rows = {r['id']:r for r in records if eligible(r,now)
            and category(r.get('category')) in ('weapon','armour')
            and (r.get('rarity') or '').lower() in ('yellow','orange','red')}
    return sorted(rows.values(),key=lambda r:(r['ended'],r['id']))


def metrics(pairs,baseline=False):
    errors, inside = [], []
    for actual,result in pairs:
        value = result.baseline if baseline else result.value
        if value is None:
            continue
        errors.append(100*(value/actual['price']-1))
        if not baseline and result.lower is not None and result.upper is not None:
            inside.append(result.lower<=actual['price']<=result.upper)
    out = dict(eligible=len(pairs),valued=len(errors),
               coverage_pct=round(100*len(errors)/len(pairs),2) if pairs else None)
    if errors:
        absolute = list(map(abs,errors))
        out.update(median_ape=round(median(absolute),2),mean_ape=round(mean(absolute),2),
                   median_signed_pct=round(median(errors),2),
                   ape_p90=round(quantiles(absolute,n=10,method='inclusive')[8],2)
                   if len(errors)>1 else round(absolute[0],2),
                   ape_bands_10_25_50_over=[sum(lo<x<=hi for x in absolute)
                                           for lo,hi in [(-1,10),(10,25),(25,50),(50,float('inf'))]])
        if inside:
            out['range_coverage_pct'] = round(100*mean(inside),2)
    return out


def report(pairs,policy):
    groups = defaultdict(list)
    for row,result in pairs:
        labels = ['category/'+category(row['category']), 'rarity/'+row['rarity'].lower()]
        labels += ['bonus/'+b for b in sorted({n for n,_ in signature(row)})]
        for label in labels:
            groups[label].append((row,result))
    shared = [(r,v) for r,v in pairs if v.value is not None and v.baseline is not None]
    return dict(policy=asdict(policy), model=metrics(pairs),baseline=metrics(pairs,True),
                paired_model=metrics(shared),paired_baseline=metrics(shared,True),
                groups={k:dict(model=metrics(v),baseline=metrics(v,True))
                        for k,v in sorted(groups.items()) if len(v)>=5})


def replay(records,now,*,policy=None,known=False,limit=500):
    p = policy or Policy()
    if not 1<=limit<=500 or len(records)>10000:
        raise ValueError('Limit replay to 500 targets and 10000 local records.')
    ordered = targets(records,now)
    pairs = []
    for t in ordered[-limit:]:
        result = estimate(t,ordered,t['ended'],exclude=t['id'],policy=p,known=known)
        pairs.append((t,result))
    return report(pairs,p)


async def database_replay(conn, before, *, limit=120, known=True, policy=None):
    """Caller supplies an authorised connection. Never read a DSN or export rows."""
    if not 1<=limit<=120 or not 0<before<=int(time.time()):
        raise ValueError('Choose a past cutoff and 1 to 120 targets.')
    p = policy or Policy()
    pairs = []
    async with asyncio.timeout(45), conn.transaction(isolation='repeatable_read',readonly=True):
        rows = await conn.fetch(f"""
            SELECT f.*,{BONUSES} AS bonuses FROM (
                SELECT * FROM auction_facts WHERE sold AND ended<$1
                  AND lower(category) IN ('weapon','armor','armour')
                  AND lower(rarity) IN ('yellow','orange','red')
                ORDER BY ended DESC,id DESC LIMIT $2
            ) f ORDER BY ended,id
        """,before,limit,timeout=4)
        for row in rows:
            t = decode(row)
            # Receipt-time filtering runs inside the query, before the row cap.
            pool = await candidates(conn,t,t['ended'],p,t['id'],known=known)
            pairs.append((t,estimate(t,pool,t['ended'],exclude=t['id'],policy=p)))
    return dict(before=before,mode='received' if known else 'completion-time',**report(pairs,p))


def fixtures():
    rows = []
    for path in sorted((Path(__file__).resolve().parents[1]/'tests'/'fixtures').glob('auction_*.json')):
        for raw in json.loads(path.read_text(encoding='utf8'))['auctionhouse']:
            rows.append(normalise(raw['id'],raw,int(time.time())))
    return rows


def synthetic():
    """Repeatable dense and sparse cohorts for exercising metrics, never calibration."""
    rows = []
    for i in range(120):
        rare = i%5==0
        armour = i%2==0
        rows.append(dict(id=i+1,uid=100+i,ended=1700000000+i*86400,sold=True,bids=2,
                         item_id=1000+i if rare else (23 if not armour else 1359),
                         category='Armor' if armour else 'Weapon',rarity='red' if rare else 'yellow',
                         bonuses=[dict(title='Impenetrable' if armour else 'Warlord',value=15)],
                         damage=None if armour else 46,accuracy=None if armour else 69,
                         armour=44 if armour else None,quality=110,
                         price=(100+i%9*3+i//7+(1000 if i%23==0 else 0))*1000000))
    return rows


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--synthetic',action='store_true')
    parser.add_argument('--limit',type=int,default=500)
    args = parser.parse_args()
    start = time.perf_counter()
    rows = synthetic() if args.synthetic else fixtures()
    output = replay(rows,int(time.time()),policy=Policy.configured(),limit=args.limit)
    print(json.dumps(dict(dataset='synthetic' if args.synthetic else 'fixtures',
                          mode='completion-time',rows=len(rows),seconds=round(time.perf_counter()-start,4),
                          **output),indent=2))
