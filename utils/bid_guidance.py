"""Read-only auction guidance. No alert, opportunity, ledger or watch mutations."""
from utils.opportunity import policy, resale_ceiling
from utils.valuation import signature
from utils.valuation_evidence import ResalePolicy


def capital_binds(p,net):
    cap=min(p['limit'],p['capital']*p['exposure']//100)
    available=p['available']
    return (cap<min(net-p['profit'],net*100//(100+p['roi'])) and
            (available is None or available>=cap))


def guidance(result,row,settings,*,complete=False,blocked=False):
    if row['source']!='auction':
        return
    p=policy(settings.get('policy',{}))
    cap=result.get('ceiling')
    if blocked:
        return
    if cap is not None and result.get('net') is not None:
        result['binding']=capital_binds(p,result['net'])
        return
    if not complete:
        return
    try:
        terms=ResalePolicy.configured()
    except ValueError:
        return
    def net(price):
        gross=price*terms.gross_pct//100
        return gross*(10000-terms.fee_bps)//10000
    fair=result.get('fair')
    if fair:
        proceeds=net(fair)
        result.update(manual_max=resale_ceiling(p,proceeds),binding=capital_binds(p,proceeds))
    elif result.get('peer_prices'):
        proceeds=[net(price) for price in result['peer_prices']]
        result.update(manual_range=[resale_ceiling(p,n) for n in proceeds],binding=capital_binds(p,proceeds[-1]))
    else:
        return
    result['reasons'].append(
        f"Manual scenario only. {terms.gross_pct}% resale, {terms.fee_bps/100:g}% fee. "
        "Sale price and timing uncertain. No automatic eligibility.")


def peers(sales,row,now,minimum):
    """Broader manual context only, requiring exact model (caller), rarity and bonus values."""
    sig=signature(row)
    axes=['armour'] if row.get('armour') else ['damage','accuracy']
    if not sig or not row.get('complete') or not row.get('rarity') or not all(row.get(k) for k in axes):
        return {}
    prices=[]
    uids=set()
    for s in sales:
        if ((s['rarity'] or '').lower()!=row['rarity'] or not 0<now-s['ended']<=180*86400
                or not s['uid'] or any(v is None for v in s['vals'])
                or tuple(sorted(zip(s['names'],s['vals'])))!=sig
                or any(s[k] is None or abs(row[k]-s[k])>5 for k in axes)):
            continue
        uids.add(s['uid'])
        prices.append(s['price'])
    if len(prices)<max(5,minimum) or len(uids)<3:
        return {}
    prices.sort()
    lower=prices[(len(prices)-1)//4]
    if prices[(3*len(prices)-1)//4]>2*lower:
        return {}
    return dict(peer_prices=[lower,prices[(len(prices)-1)//2]],peer_count=len(prices))
