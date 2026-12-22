"""Live marks for manual positions. No inferred trades or balances."""
from utils import trading_ledger as ledger, opportunity_store as db
from utils.opportunity import evidence, policy
from utils.valuation_queries import resolve


async def mark(c, buy):
    try:
        v = await resolve(c,'uid',str(buy['uid']))
    except ValueError:
        return None
    ev = evidence(v)
    if (not v.value or v.unreliable_source or ev['conflict'] or
            (v.target.get('name') or '').casefold()!=buy['name'].casefold() or
            buy.get('item_id') and buy['item_id']!=v.target.get('item_id')):
        return None
    return ev


def exposure(rows, bids, capital, now):
    t = ledger.performance(rows,bids,capital,now)
    owned = {r['buy']['uid'] for r in rows if not r.get('void') and 'sale' not in r}
    linked = {r['buy'].get('watch') for r in rows if not r.get('void')}
    active = [w for w in bids if w['auction'] not in linked and w['data'].get('uid') not in owned
              and w['purpose']!='personal' and w['ends']>now and not w['complete']]
    t['potential'] = sum(max(w['maximum'] or 0,w['committed'] or 0) for w in active)
    t['uncapped'] = sum(not w['maximum'] for w in active)
    t['uncommitted'] = sum(not w['bid'] for w in active)
    return t


async def inventory(c,owner,now,page=1,save=False):
    settings,_ = await db.profile(c,owner)
    rows = await ledger.positions(c,owner)
    capital = policy(settings.get('policy',{}))['capital']
    t = exposure(rows,await ledger.watches(c,owner),capital,now)
    equipped = {x.get('uid') for x in settings.get('owned',{}).values() if x.get('equipped')}
    holdings = [r for r in rows if not r.get('void') and 'sale' not in r]
    lines = [f"Open {len(holdings)} · personal costs ${t['personal']:,} separate · resale stock ${t['stock']:,}",
             f"Recorded headroom ${t['available']:,} before {t['unknown']} unknown amounts · not Torn cash",
             f"Reported commitments ${t['committed']:,} · {t['uncommitted']} uncommitted active watches",
             f"Active resale/unspecified watch limits incl bids ${t['potential']:,} · {t['uncapped']} uncapped",
             f"Realised resale ${t['realised']:,} · purchase turnover {t['turnover']:.2f}×"]
    release = missing = 0
    if not holdings:
        lines.append('No open positions. Record manual purchases with /ledger buy.')
    for r in holdings[(page-1)*4:page*4]:
        b = r['buy']
        cost = ledger.totals(r,now)
        uid = b['uid']
        ask = r['listings'][-1]['price'] if r['listings'] else 'unknown'
        state = 'equipped' if uid in equipped else 'owned'
        lines.append(f"#{r['id']} {b['name'][:60]} UID {uid} · {state} · {b['purpose']} · last ask {ask}")
        lines.append(f"Cost ${cost['cost']:,} · {cost['held_days']:.1f} days · {100*cost['cost']/capital:.1f}% of base")
        ev = await mark(c,b)
        if not ev:
            lines.append('Insufficient or conflicting UID evidence')
            missing += 1
            continue
        previous = r.get('mark',{})
        fair = ev['fair']
        trend = f" · change {fair-previous['fair']:+,} vs saved" if previous else ''
        lines.append(f"Fair ${fair:,} · unrealised {fair-cost['cost']:+,}{trend}")
        lines.append(f"{ev['confidence']} · {ev['liquidity']} · conservative net {ev['net'] if ev['net'] is not None else 'unsupported'}")
        if b['purpose']=='resale':
            if ev['net'] is None:
                missing += 1
            else:
                release += ev['net']
        if save:
            await ledger.change(c,owner,'mark',r['id'],dict(uid=uid,fair=fair,at=now),now)
    lines.append(f"Page {page} · potential resale release ${release:,} · {missing} unsupported. /ledger for detail and category shares.")
    return lines
