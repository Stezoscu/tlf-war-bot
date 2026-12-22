"""Private, bounded auction replays. No lookup of later valuations."""
import json
from collections import defaultdict

from utils.opportunity import fresh


def window(x, now):
    if x['source']!='auction':
        return 'market'
    remaining=x['ends']-now
    if remaining<=0:
        return 'ended'
    return 'early' if remaining>900 else '15m' if remaining>300 else '5m'


def stage(d, now):
    x=d['item']
    if not fresh(x,now) or d['evidence'].get('conflict'):
        return 'unknown'
    if not (d['personal'] or d['resale']):
        if x['source']=='auction' and ('over personal limit' in d['reasons'] or
                (d['ceiling'] is not None and x['price']>d['ceiling'])):
            return 'over ceiling'
        return d['kind']
    period=window(x,now)
    if period=='market':
        return 'immediate ask'
    room=d['personal'] and (d.get('personal_limit') is None or x['price']<d['personal_limit'])
    if not room and not (d['resale'] and x['price']<d['ceiling']):
        return 'no bid room'
    if period=='early':
        return 'early watch'
    if period!=window(x,d['evidence'].get('valued_at',d['evaluated'])):
        return 'awaiting check'
    return 'near close'


def snapshot(d):
    x=d['item']
    return dict(at=d['evaluated'],stamp=x['stamp'],bid=x['price'],ends=x['ends'],
                uid=x.get('uid'),item=x['item_id'],stage=stage(d,d['evaluated']),
                ceiling=d['ceiling'],net=d['evidence']['net'],cost=d['policy']['cost'],
                personal=d['personal'],resale=d['resale'],limit=d.get('personal_limit'))


def outcome(checks, sale, now):
    checks=sorted(checks,key=lambda z:z['at'])
    candidates=[z for z in checks if z['stage'] in ('early watch','near close')]
    if not candidates:
        return None
    first=candidates[0]
    last=checks[-1]
    result=dict(initial=checks[0]['bid'],first=first,last=last,
                status='unknown' if last['ends']<=now else 'pending',
                early=any(z['stage']=='early watch' for z in candidates),
                near=any(z['stage']=='near close' for z in candidates),
                exceeded=any(z['stage'] in ('over ceiling','no bid room') and z['at']>=first['at']
                             for z in checks))
    if not sale or not sale['sold'] or not sale['price'] or not sale['ended'] or sale['ended']>now:
        return result
    result['status']='unknown'
    if not first['uid'] or any((z['uid'],z['item'])!=(sale['uid'],sale['item_id']) for z in checks):
        return result
    end=sale['ended']
    before=[z for z in checks if z['at']<end and z['stamp']<end]
    if not before or first['at']>=end:
        return result
    last=before[-1]
    price=sale['price']
    result.update(status='confirmed',last=last,close=price,notice=end-first['at'],
                  age=last['at']-last['stamp'],capital=price+last['cost'])
    if last['stage'] in ('unknown','awaiting check'):
        return result
    if last.get('personal') and last.get('limit') is not None:
        result['personal_fit']=price<=last['limit']
    ceiling=last['ceiling']
    if ceiling is None or last['net'] is None:
        return result
    profit=last['net']-result['capital']
    result.update(profit=profit,roi=profit*100/result['capital'],
                  below=price<ceiling,within=price<=ceiling,
                  plus5=price*105<=ceiling*100,plus10=price*110<=ceiling*100)
    return result


async def review(c,owner,now):
    rows=await c.fetch("""
        SELECT o.identity,o.result,a.result AS decision FROM opportunity o
        LEFT JOIN opportunity_alert a ON a.evaluation=o.id
        WHERE o.owner_id=$1 AND o.source='auction' AND o.evaluated>=$2
        ORDER BY o.id DESC LIMIT 5000
    """,owner,now-604800,timeout=4)
    groups=defaultdict(list)
    for row in rows:
        d=json.loads(row['result'])
        checks=d.get('checks') or [snapshot(d)]
        if row['decision']:
            checks.append(snapshot(json.loads(row['decision'])))
        groups[row['identity']].extend(checks)
    sales={s['id']:s for s in await c.fetch("""
        SELECT id,sold,ended,uid,item_id,price FROM auction_facts WHERE id=ANY($1::bigint[])
    """,list(groups),timeout=3)}
    return {k:r for k,v in groups.items() if (r:=outcome(v,sales.get(k),now))}


def summary(results):
    rows=list(results.values())
    def count(key):
        return sum(bool(r.get(key)) for r in rows)
    return (f"Auction IDs (7d, latest 5000 auction rows) · early {count('early')} · near {count('near')} "
            f"· ceiling reached/exceeded {count('exceeded')} · confirmed {sum(r['status']=='confirmed' for r in rows)} "
            f"· below resale ceiling {count('below')} · unknown {sum(r['status']=='unknown' for r in rows)} "
            f"· pending {sum(r['status']=='pending' for r in rows)}")


def examples(results,page):
    lines=[summary(results)]
    ordered=sorted(results.items(),key=lambda pair:pair[1]['status']!='confirmed')
    for k,r in ordered[3*(page-1):3*page]:
        first,last=r['first'],r['last']
        lines.append(f"#{k} UID {first['uid']} · {r['status']} · bids {r['initial']:,} → {last['bid']:,} "
                     f"· first/latest resale caps {first['ceiling']} / {last['ceiling']} · personal cap {last.get('limit')} "
                     f"· age {last['at']-last['stamp']}s · recorded end <t:{last['ends']}>")
        if 'close' in r:
            lines.append(f"Close {r['close']:,} · notice {r['notice']}s · capital {r['capital']:,}")
        if 'profit' in r:
            lines.append(f"Within cap {r['within']} · +5% {r['plus5']} · +10% {r['plus10']} "
                         f"· hypothetical {r['profit']:+,} ({r['roi']:+.1f}%)")
    return '\n'.join(lines+['Observed only. No win, ownership or realised return implied.'])
