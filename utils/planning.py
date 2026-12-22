"""Owner-only accounting and notional allocation. No funds move."""
from collections import Counter
from statistics import mean, median

from utils import trading_ledger as ledger, opportunity_store as db
from utils.currency import convert
from utils.opportunity import SLOTS, policy, personal_limit
from utils.portfolio import mark


def results(rows,now,capital):
    buys = [r for r in rows if not r.get('void') and r['buy']['purpose']=='resale']
    closed = [r for r in buys if 'sale' in r]
    totals = [ledger.totals(r,now) for r in closed]
    cost = sum(t['cost'] for t in totals)
    profit = sum(t['realised'] for t in totals)
    gross = sum(r['sale']['price'] for r in closed)
    expense = sum(ledger.totals(r,now)['cost'] for r in buys)
    lines = [f"Resale purchases {len(buys)} · spent ${expense:,} · turnover {expense/capital:.2f}×",
             f"Confirmed disposals {len(closed)} · gross ${gross:,} · selling costs ${gross-cost-profit:,}",
             f"Realised net ${profit:,} · personal and hypothetical results excluded"]
    if closed:
        wins = sum(t['realised']>0 for t in totals)
        losses = sum(t['realised']<0 for t in totals)
        days = [t['held_days'] for t in totals]
        lines += [f"Return {profit/cost:.1%} · wins {wins/len(days):.1%} · losses {losses/len(days):.1%}",
                  f"Holding days · mean {mean(days):.1f} · median {median(days):.1f}"]
        for label,event,key in [('Equipment','buy','category'),('Bonus group','buy','bonuses'),
                                 ('From','buy','source'),('To','sale','source')]:
            by = Counter()
            for r,t in zip(closed,totals):
                by[r[event].get(key) or 'unknown'] += t['realised']
            lines.extend(f"{label} · {k[:60]} {amount:+,}" for k,amount in by.most_common())
        pairs = [(r['buy']['expected_profit'],t['realised']) for r,t in zip(closed,totals)
                 if r['buy'].get('expected_profit') is not None]
        lines.insert(5,f"Frozen estimates {len(pairs)}/{len(closed)} · expected ${sum(x for x,y in pairs):,} vs actual ${sum(y for x,y in pairs):,}")
    return profit, lines


def money(n,rates=None):
    rate = convert(n,rates=rates)
    return f"T${n:,} · {rate.packs:.2f} DP ({rate.whole} whole) · £{rate.gbp:.2f} indicative"


def allocate(settings,pct):
    if type(pct)!=int or not 0<=pct<=100:
        raise ValueError('Choose 0 to 100 percent.')
    settings['goal_pct']=pct


def target_cost(rule,decisions):
    asks=[d['item']['price'] for d in decisions if d['personal'] and d['item']['source']=='market'
          and d['item']['name'].casefold()==rule['name'].casefold()]
    return (min(asks),True) if asks else (rule.get('target') or None,False)


def vanguard_progress(settings, rows, now, capital):
    profit,_ = results(rows,now,capital)
    pct = settings.get('goal_pct',0)
    covered = {r['slot'] for r in settings.get('owned',{}).values()
               if r['slot'] in SLOTS[:5] and r['name'].casefold().startswith('vanguard ')}
    return covered,pct,max(0,profit)*pct//100


async def plan(c,owner,now,slot=None):
    settings,_ = await db.profile(c,owner)
    rows = await ledger.positions(c,owner)
    capital = policy(settings.get('policy',{}))['capital']
    covered,pct,funds = vanguard_progress(settings,rows,now,capital)
    def funding(value):
        return money(value,settings.get('goal_rates'))
    owned = list(settings.get('owned',{}).values())
    slots = SLOTS[:5]
    lines = [f"Vanguard owned {len(covered)}/5 · {pct}% notional realised allocation {funding(funds)}",
             "Compare one alternative at a time. Excludes replacement proceeds and unrealised gains. Check spent funds."]
    rules = sorted(settings.get('rules',{}).values(),key=lambda r:-r['priority'])
    if not rules:
        lines.append('Set /equipmentprofile rules or apply the Dexterity target preset.')
    matches,_ = await db.current(c,owner,now) if rules else ([],0)
    missing = set(slots)-covered
    targets = {}
    for s in slots:
        if slot and slot!=s:
            continue
        current = [r for r in owned if r['slot']==s]
        lines.append(s.upper()+' · '+(', '.join(r['name']+(' equipped' if r.get('equipped') else ' owned') for r in current) or 'unconfirmed'))
        for piece in current:
            if piece.get('equipped') and piece.get('uid'):
                ev = await mark(c,piece)
                lines.append(f"Possible replacement net {ev['net'] if ev and ev['net'] is not None else 'unknown'}")
                break
        for r in rules:
            if r['slot']!=s:
                continue
            name = r['name']
            if not r.get('exception') and (any(x['priority']>=r['priority'] for x in current) or
                    s in covered and not name.lower().startswith('vanguard ')):
                continue
            estimate,asks=target_cost(r,matches)
            target = r.get('target') or None
            maximum = personal_limit(r,settings)
            if estimate and name.lower().startswith('vanguard ') and s in missing:
                targets.setdefault(s,estimate)
            lines.append(f"P{r['priority']} {name} · preferred {r.get('preferred','—')} {r.get('preferred_value','')} · target {target or '—'} · max {maximum if maximum is not None else '—'}")
            lines.append(('Cached ask ' if asks else 'Manual budget ')+
                         (f"${estimate:,} · gap {funding(max(0,estimate-funds))}" if estimate else 'unknown'))
    if not slot and missing<=targets.keys():
        lines.insert(1,'Vanguard remaining gap '+funding(max(0,sum(targets.values())-funds)))
    lines.append('Manual priorities. Hit avoidance and damage mitigation differ. No combat or set-effect prediction.')
    return lines
