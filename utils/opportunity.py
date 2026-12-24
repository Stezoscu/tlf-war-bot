"""Owner-independent inputs, private acquisition rules and exact resale arithmetic."""
from utils.market_source import INTERVAL
from utils.valuation import signature

DEFAULT = dict(capital=1_000_000_000, exposure=20, limit=200_000_000, profit=10_000_000,
               roi=15, exceptional=25, cost=0, available=None)
SLOTS = ('body','head','hands','legs','feet','primary','secondary','melee')
ARMOUR = ('Body','Helmet','Gloves','Pants','Boots')


def preset():
    owned, rules = {}, {}
    for slot, suffix in zip(SLOTS, ARMOUR):
        for brand, head, rank in [('Vanguard','Respirator',4), ('Delta','Gas Mask',2),
                                  ('Marauder','Face Mask',3)]:
            name = brand+' '+(head if slot=='head' else suffix)
            rules[name.lower()] = dict(name=name, slot=slot, priority=rank)
    return dict(owned=owned, rules=rules)


def policy(values):
    p = {**DEFAULT, **values}
    for key, value in p.items():
        if key=='available' and value is None:
            continue
        if key not in DEFAULT:
            raise ValueError('Unsupported setting.')
        if type(value) is not int or not 0 <= value <= 10**15:
            raise ValueError('Use nonnegative whole amounts.')
    if (not 0 < p['capital'] <= DEFAULT['capital'] or not 0 < p['exposure'] <= 20
            or not 0 < p['limit'] <= DEFAULT['limit'] or p['profit'] < DEFAULT['profit']
            or not 15 <= p['roi'] <= 10000 or p['exceptional'] < 25):
        raise ValueError('Only tighter limits than the approved resale policy are allowed.')
    return p


def personal_limit(rule,profile):
    caps=[n for n in (rule.get('maximum') or None,profile.get('budget')) if n is not None]
    return min(caps) if caps else None


def personal(item, profile):
    name = item['name'].casefold()
    rule = profile.get('rules',{}).get(name)
    if not rule:
        return False, ['no matching personal rule']
    if rule.get('uid') and rule['uid']!=item.get('uid'):
        return False, ['different target UID']
    all_owned = list(profile.get('owned',{}).values())
    slot = rule['slot']
    owned = [x for x in all_owned if x['slot']==slot]
    if any(x.get('uid') and x['uid']==item.get('uid') for x in all_owned):
        return False, ['already owned UID']
    if not rule.get('exception'):
        if any(x['name'].casefold().startswith('vanguard ') and not name.startswith('vanguard ')
               for x in owned):
            return False, ['Vanguard already owned in slot']
        if any(x['priority'] >= rule['priority'] for x in owned):
            return False, ['existing slot has equal or higher priority']
    if rule.get('set_name'):
        required = set(SLOTS[:5]) - {slot}
        if rule.get('independent_head'):
            required.discard('head')
        have = {x['slot'] for x in all_owned if x['name'].casefold().startswith(rule['set_name'].casefold()+' ')}
        if not required <= have:
            return False, ['other set slots missing']
    for key in ('damage','accuracy','armour','quality'):
        if key in rule and (item.get(key) is None or item[key]<rule[key]):
            return False, ['minimum '+key+' unmet']
    limit=personal_limit(rule,profile)
    if limit is not None and item['price']>limit:
        return False, ['over personal limit']
    bonuses = signature(item)
    notes = [f"{slot} priority {rule['priority']}"]
    for key, threshold in [('required','minimum'),('preferred','preferred_value')]:
        if rule.get(key):
            ok = any(n==rule[key].casefold() and v>=rule.get(threshold,0) for n,v in bonuses)
            if key=='required' and not ok:
                return False, ['required bonus unmet']
            notes.append(key+(' met' if ok else ' missing'))
    if rule.get('target'):
        notes.append('within target' if item['price']<=rule['target'] else 'above target')
    return True, notes


def evidence(v):
    a = v.assess()
    return dict(model=v.policy.version, method=a.version, confidence=a.confidence,
                liquidity=a.liquidity.label, matches=len(v.matches), effective=v.effective, sales_30=a.liquidity.counts[2], fair=v.value, lower=v.lower, upper=v.upper,
                gross=a.gross, net=a.net, supported=a.eligible, restriction=a.restriction,
                rationale=list(a.reasons), haircut_base_pct=a.policy.gross_pct if a.policy else None,
                fee_bps=a.policy.fee_bps if a.policy else None,
                conflict=any(s['item_id']!=v.target['item_id'] for s in v.uid_sales))


def issues(x, now):
    reasons = []
    age = now-x['stamp']
    if age < 0:
        reasons.append('future timestamp')
    if age > (180 if x['source']=='bazaar' else 2*INTERVAL[x['source']]):
        reasons.append('stale '+x['source'])
    if x.get('error'):
        reasons.append('incomplete or superseded scan')
    if x['source']=='auction' and x.get('ends',0)<=now:
        reasons.append('end elapsed')
    if x.get('conflict'):
        reasons.append('conflicting UID attributes')
    return reasons


def fresh(x, now):
    return not issues(x,now)


def resale_ceiling(p,net):
    limits = [net-p['profit'], net*100//(100+p['roi']), p['limit'], p['capital']*p['exposure']//100]
    if p['available'] is not None:
        limits.append(p['available'])
    return max(0,min(limits)-p['cost'])


def assess(x, ev, profile, now):
    p = policy(profile.get('policy',{}))
    price = x['price']
    cost = price+p['cost']
    problems = issues(x,now)
    if ev.get('conflict'):
        problems.append('UID item mismatch')
    if price<=0:
        problems.append('missing price')
    valid = not problems
    own, reasons = personal(x,profile)
    reasons.extend(problems)
    own = own and valid
    net = ev['net']
    profit = None if net is None else net-cost
    ceiling = None
    ok = False
    if ev['supported'] and net is not None:
        ceiling = resale_ceiling(p,net)
        ok = valid and price<=ceiling
        if price>ceiling:
            reasons.append('above resale ceiling')
    else:
        reasons += [ev['restriction'] or 'unsupported resale', *ev['rationale']]
    review = valid and not ok and (x.get('rarity') or '').lower()=='orange'
    kind = 'both' if own and ok else 'personal' if own else 'resale' if ok else 'manual' if review else 'ineligible'
    rule=profile.get('rules',{}).get(x['name'].casefold(),{})
    return dict(item=x, evidence=ev, policy=p, evaluated=now, age=now-x['stamp'], kind=kind,
                personal_limit=personal_limit(rule,profile),
                personal=own, resale=ok, manual=review, reasons=reasons, capital=cost,
                exposure=100*cost/p['capital'], profit=profit, ceiling=ceiling,
                roi=100*profit/cost if cost and profit is not None else None,
                fees=ev['gross']-net if net is not None else None,
                exceptional=ok and profit*100>=cost*p['exceptional'])
