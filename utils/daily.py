"""Bounded daily priorities shared by the private browser and Discord."""
from collections import Counter

from commands.auction_watch import safe, freshness
from utils import auction_outcomes, auction_watch, opportunity_store as db
from utils import planning, portfolio, trading_ledger as ledger
from utils.api import client
from utils.market_source import INTERVAL
from utils.opportunity import policy, SLOTS


def watches(rows,now):
    active = [w for w in rows if not w['complete'] and w['ends']>now]
    active.sort(key=lambda w:(w['ends']>now+900,not w['bid'],w['ends']))
    lines = [f"**Auctions** · {len(active)} active · {sum(w['bid'] for w in active)} reported bids · "
             f"{sum(w['ends']<=now+900 for w in active)} ending in 15m · {len(rows)-len(active)} ended to check"]
    for w in active[:3]:
        data=w['data']
        bid=f"${data['price']:,}" if data.get('bids') else 'none'
        committed=w['committed'] or ('unknown' if w['bid'] else 'watch only')
        lines.append(f"#{w['auction']} {safe(data['name'])[:40]} <t:{w['ends']}:R> · cached bid {bid} · "
                     f"max {w['maximum'] or 'unset'} · committed {committed} · {freshness(w,now)}")
    lines.append('Check extensions and actual bids at <https://www.torn.com/amarket.php>.')
    return '\n'.join(lines)


def shortlist(rows,now):
    ranked=[]
    counts=Counter()
    order=('near close','immediate ask','early watch','manual')
    for d in rows:
        stage=auction_outcomes.stage(d,now)
        if stage not in order:
            continue
        counts[stage]+=1
        counts['personal']+=d['personal']
        counts['resale']+=d['resale']
        x=d['item']
        ranked.append((order.index(stage),x.get('ends') or 0,not d['personal'],x['price'],d))
    lines=['**Review next** · '+' · '.join(f'{name} {counts[name]}' for name in (*order,'personal','resale'))]
    ordered=sorted(ranked,key=lambda r:r[:4])
    # Preserve a slot for each stage even if a broad personal rule matches hundreds of asks.
    first={}
    for row in ordered:
        first.setdefault(row[0],row)
    picks=list(first.values())
    for row in ordered:
        if len(picks)>=4:
            break
        if row is not first[row[0]]:
            picks.append(row)
    for index,_,_,_,d in picks:
        x=d['item']
        ev=d['evidence']
        label='ask' if x['source']=='market' else 'bid'
        cap=d.get('personal_limit') if d['personal'] else d.get('ceiling')
        lines.append(f"{order[index]} · {d['kind']} · {safe(x['name'])[:45]} #{x['identity']} · {label} ${x['price']:,} · "
                     f"{now-x['stamp']}s old · {ev['confidence']}/{ev['liquidity']} · "
                     f"{'personal limit' if d['personal'] else 'resale limit'} {cap if cap is not None else 'unset'}")
    if counts['personal']:
        capped=sum(d.get('personal_limit') is not None for *_,d in ranked if d['personal'])
        lines.append(f"Personal matches · {capped} capped · {counts['personal']-capped} uncapped. Review Setup.")
    lines.append('Bids may rise. Verify asks at <https://www.torn.com/page.php?sid=ItemMarket>.')
    return '\n'.join(lines)


async def positions(c,rows,t,now):
    opened=[r for r in rows if not r.get('void') and 'sale' not in r and r['buy']['purpose']=='resale']
    opened.sort(key=lambda r:r['buy']['at'])
    lines=[f"**Resale inventory** · {len(opened)} open · cost ${t['stock']:,} · oldest first"]
    for r in opened[:2]:
        b=r['buy']
        a=await portfolio.mark(c,b)
        total=ledger.totals(r,now)
        review='review · no reliable mark'
        if a:
            review=f"fair ${a['fair']:,} · {a['confidence']}/{a['liquidity']} · "
            review+=f"net ${a['net']:,}" if a['net'] is not None else 'review · unsupported net'
            if a['net'] is not None and a['net']<total['cost']:
                review+=' · below cost'
        lines.append(f"#{r['id']} {safe(b['name'])[:40]} · {total['held_days']:.1f}d · ${total['cost']:,} · {review}")
    return '\n'.join(lines)


def goals(settings,decisions,profit):
    held=list(settings.get('owned',{}).values())
    slots=SLOTS[:5]
    covered={x['slot'] for x in held if x['name'].lower().startswith('vanguard ') and x['slot'] in slots}
    missing=set(slots)-covered
    rules=sorted(settings.get('rules',{}).values(),key=lambda r:-r['priority'])
    targets={}
    options=[]
    for rule in rules:
        slot=rule['slot']
        if slot not in missing:
            continue
        if not rule.get('exception') and any(x['slot']==slot and x['priority']>=rule['priority'] for x in held):
            continue
        value,_=planning.target_cost(rule,decisions)
        if rule['name'].lower().startswith('vanguard '):
            if value:
                targets.setdefault(slot,value)
        elif len(options)<3:
            options.append(safe(rule['name'])[:36])
    funds=max(0,profit)*settings.get('goal_pct',0)//100
    funding=lambda n:planning.money(n,settings.get('goal_rates'))
    lines=[f"**Vanguard** · {len(covered)}/5 · missing "+(', '.join(sorted(missing)) or 'none')]
    current=[safe(r['name'])[:38]+(' (equipped)' if r.get('equipped') else '') for r in held if r['slot'] in slots]
    lines+=['Owned · '+(', '.join(current[:6]) or 'unconfirmed in Setup'),
            'Other targets · '+(', '.join(options) or 'none configured or eligible'),
            'Notional realised allocation · '+funding(funds)]
    if missing<=targets.keys():
        cost=sum(targets.values())
        lines.append(f"Cached asks or manual targets ${cost:,} · gap "+funding(max(0,cost-funds)))
    else:
        lines.append(f"Partial targets ${sum(targets.values()):,} · need prices for "+', '.join(sorted(missing-targets.keys())))
    return '\n'.join(lines)


async def brief(c,owner,now):
    settings,revision=await db.profile(c,owner)
    scope=owner if revision else 0
    bids=await auction_watch.watches(c,owner)
    rows=await ledger.positions(c,owner)
    p=policy(settings.get('policy',{}))
    t=portfolio.exposure(rows,bids,p['capital'],now)
    profit,results=planning.results(rows,now,p['capital'])
    available=0 if t['unknown'] else max(0,t['available'])
    if p['available'] is not None:
        available=min(available,p['available'])
    decisions,n=await db.current(c,owner,now)
    lines=[watches(bids,now),shortlist(decisions,now),
           f"**Recorded resale capital** · ${available:,} usable under recorded limits · ${t['committed']:,} bid commitments · "
           f"{t['unknown']} unknown · potential active limits ${t['potential']:,} plus {t['uncapped']} uncapped. Actual cash unknown.",
           await positions(c,rows,t,now),
           '**Confirmed trades** · '+f"gains ${t['gains']:,} · losses ${t['losses']:,}\n"+'\n'.join(results[:6]),
           goals(settings,decisions,profit)]
    scans=await c.fetch("""SELECT source,stamp,error FROM market_scan JOIN market_watch USING(item_id)
                        WHERE enabled LIMIT 80""")
    valid=sum(1 for r in scans if not r['error'] and r['stamp'] and 0<=now-r['stamp']<=2*INTERVAL[r['source']])
    lines.append(f"**Coverage** · {len(scans)//2} items · {valid}/{len(scans)} fresh complete feeds · "
                 f"{sum(bool(r['error']) for r in scans)} incomplete · {len(decisions)}/{n} current evaluations\n"
                 +client.usage().split(' elapsed_s')[0]+' · stale and incomplete evidence suppressed')
    # Each optional query gets its own rollback boundary, including inside a read transaction.
    try:
        async with c.transaction():
            weekly=await db.alerts.weekly(c,scope,now)
        alerts='\n'.join(weekly.splitlines()[:-1])
    except TimeoutError:
        alerts='Weekly summary timed out. Retry in Monitoring.'
    try:
        async with c.transaction():
            m=await auction_outcomes.review(c,scope,now,aggregate=True)
        validation=(f"7d · early {m['early']} · near {m['near']} · confirmed {m['confirmed']} · "
                    f"below ceiling {m['below']} · pending {m['pending']} · unknown {m['unknown']}\n"
                    f"Forward · {m['within20']}/{m['priced']} within 20% · illustrative only")
    except TimeoutError:
        validation='Auction review timed out. Retry in Outcomes.'
    lines.append('**Silent monitoring** · '+('personal profile' if revision else 'public baseline')+'\n'+
                 alerts+'\n'+validation)
    return lines
