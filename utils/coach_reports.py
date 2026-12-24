"""Field allowlists for Coach v1. Call only inside the authenticated read transaction."""
from dataclasses import asdict
from statistics import median

from commands.valuation import manual_input
from utils import auction_watch, opportunity_store as db, planning, portfolio, trading_ledger as ledger
from utils.auction_outcomes import stage
from utils.currency import convert
from utils.market_queries import coverage
from utils.opportunity import issues, personal_limit, policy, SLOTS
from utils.valuation_queries import resolve


def select(row, fields):
    return {k:row.get(k) for k in fields.split()}


def paginate(rows, f):
    page = f.get('page',1)
    start = (page-1)*20
    return dict(page=page,total=len(rows),items=rows[start:start+20])


def observation(x,now):
    return dict(select(x,'source identity item_id name uid rarity price stamp ends'),
                kind='bid' if x['source']=='auction' else 'ask',issues=issues(x,now))


async def valuation(c,op,f):
    if 'uid' in f:
        v = await resolve(c,'uid',str(f['uid']))
    else:
        manual = manual_input(*(f.get(k) for k in
            'rarity bonus value second second_value damage accuracy armour quality'.split()))
        v = await resolve(c,'manual',str(f['item_id']),manual)
    a = v.assess()
    conflict = any(r['item_id']!=v.target['item_id'] for r in v.uid_sales)
    out = dict(item_id=v.target['item_id'],uid=v.target.get('uid'),cutoff=v.cutoff,
               model=v.policy.version,method=a.version,confidence=a.confidence,
               liquidity=a.liquidity.label,limitations=v.notes+list(a.reasons),
               matches=len(v.matches),oldest=v.oldest,newest=v.newest,
               unreliable=v.unreliable_source or conflict,
               observation_stamp=(v.observation or {}).get('stamp'))
    if op=='valuation':
        out.update(fair=v.value,lower=v.lower,upper=v.upper)
        if out['unreliable']:
            out.update(fair=None,lower=None,upper=None)
    else:
        out.update(median=median(x['price'] for x in v.matches) if v.matches else None,
                   recent_30d=v.recent,effective=round(v.effective,2))
    return out


async def health(c):
    feeds = []
    for source in ('market','auction'):
        r = await coverage(c,source)
        feeds.append(dict(select(r,'source watches usable due incomplete failures stale'),
                          last_complete=int(r['latest'].timestamp()) if r['latest'] else None))
    primary = await c.fetchrow("SELECT failures,last_completed_at FROM auction_live_state WHERE stream='primary'")
    last = primary and primary['last_completed_at']
    return dict(feeds=feeds,primary_completed=int(last.timestamp()) if last else None,
                primary_failures=primary['failures'] if primary else None,
                indexed=await c.fetchval('SELECT processed FROM auction_index_state WHERE id=1'))


async def report(c, owner, op, f, now):
    if op=='health':
        return await health(c)
    if op=='conversion':
        rates = {dst:f[src] for src,dst in [('dollars_per_pack','dollars'),('gbp_per_25','gbp')] if src in f}
        out = asdict(convert(f['amount'],now=now,rates=rates))
        for k in ('packs','gbp','whole_gbp','gbp_per_25'):
            out[k] = str(out[k])
        return out
    if op in ('valuation','comparables'):
        return await valuation(c,op,f)
    if op in ('prices','observations'):
        rows = [observation(x,now) for x in (await db.observations(c)).values()
                if x['item_id']==f['item_id']]
        if op=='observations':
            return paginate(sorted(rows,key=lambda x:(x['source'],x['identity'])),f)
        out = {}
        for kind in ('ask','bid'):
            valid = [x for x in rows if x['kind']==kind and not x['issues'] and x['price']>0]
            amounts = [x['price'] for x in valid]
            out[kind] = dict(count=len(valid),lowest=min(amounts,default=None),
                             median=median(amounts) if valid else None,
                             newest=max((x['stamp'] for x in valid),default=None))
        return out

    if not owner:
        raise ValueError
    if op=='watches':
        rows = []
        for w in await auction_watch.watches(c,owner):
            if w['complete'] or w['ends']<=now:
                continue
            times = [w['ends']-seconds for seconds,enabled,sent in
                     [(900,'fifteen','sent15'),(300,'five','sent5')] if w[enabled] and not w[sent]]
            rows.append(dict(select(w,'auction ends stamp fetched missing failed'),
                             uid=w['data'].get('uid'),reminder_times=times,
                             pending=w['pending'] is not None,ceiling_enabled=w['ceiling']))
        return paginate(rows,f)
    if op in ('upgrades','resale'):
        decisions,population = await db.current(c,owner,now)
        rows = []
        for d in decisions:
            if d['personal' if op=='upgrades' else 'resale']:
                rows.append(dict(observation(d['item'],now),evaluated=d['evaluated'],stage=stage(d,now),
                                 limit=d['personal_limit' if op=='upgrades' else 'ceiling'],
                                 evidence=select(d['evidence'],'model method fair confidence liquidity matches')))
        return dict(paginate(rows,f),population=population)

    settings,_ = await db.profile(c,owner)
    if op=='strategy':
        from utils.strategy import EMPTY, FIELDS
        plan=settings.get('strategy',EMPTY)
        rows=[dict(kind=kind,**select(x,' '.join(FIELDS))) for kind in ('owned','targets') for x in plan[kind]]
        return dict(paginate(rows,f),budget=plan.get('budget'))
    if op in ('equipment','targets'):
        group = 'owned' if op=='equipment' else 'rules'
        rows = []
        for _,x in sorted(settings.get(group,{}).items()):
            row = select(x,'name slot uid priority')
            if op=='equipment':
                row['equipped'] = x.get('equipped')
            else:
                row.update(select(x,'target maximum required minimum preferred preferred_value damage accuracy armour quality set_name independent_head exception'))
                row['effective_limit'] = personal_limit(x,settings)
            rows.append(row)
        return paginate(rows,f)

    capital = policy(settings.get('policy',{}))['capital']
    positions = await ledger.positions(c,owner)
    if op=='vanguard':
        covered,pct,funds = planning.vanguard_progress(settings,positions,now,capital)
        return dict(covered=sorted(covered),missing=sorted(set(SLOTS[:5])-covered),
                    allocation_percent=pct,notional_funds=funds)
    totals = portfolio.exposure(positions,await auction_watch.watches(c,owner),capital,now)
    if op=='capital':
        return select(totals,'capital stock committed unknown available potential uncapped uncommitted')
    if op=='portfolio':
        rows = [dict(select(r['buy'],'name uid purpose at'),cost=ledger.totals(r,now)['cost'])
                for r in positions if not r.get('void') and 'sale' not in r]
        return dict(paginate(rows,f),**select(totals,'personal stock realised closed'))
    raise ValueError
