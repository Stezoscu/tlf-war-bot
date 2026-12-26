"""On-demand aggregate diagnostic only. Pass a read-only connection and one complete index."""
import asyncio
from collections import Counter, defaultdict

from utils import market_source, opportunity_store, overlay
from utils.overlay_match import Research, match
from utils.valuation import signature


async def measure(c,index,now):
    assert await c.fetchval('SHOW transaction_read_only')=='on'
    if not 0<=now-index.stamp<=1800:
        raise ValueError('No fresh global snapshot')
    counts=Counter()
    groups=defaultdict(Counter)
    examples=[]
    research=Research({})
    for model in index.models.values():
        for x in model.values():
            rarity=(x.get('rarity') or '').lower()
            if x['ends']<=now or rarity not in ('yellow','orange','red'):
                continue
            # Reconstruct inputs from the publication. This measures the backend, not DOM extraction.
            r={k:x[k] for k in ('name','source','item_id','damage','accuracy','armour','price') if x.get(k)}
            seller=market_source.seller_name(x['id'],x['stamp'])
            if seller:
                r['seller']=seller
            minimal,kind=match(r,model.values(),now)
            full,how=match(dict(r,approx=x['ends']),model.values(),now)
            e=await opportunity_store.evaluate(c,x,now)
            p=overlay.panel(x,r,dict(evidence=e),{},now)
            if not e['fair']:
                inputs=dict(r,rarity=rarity,bonuses=x['bonuses'],complete=bool(signature(x)))
                v=await research.estimate(c,inputs,now,range_only=True)
                if v.get('range'):
                    p.update(v)
            cap=p.get('ceiling')
            manual=p.get('manual_max')
            interval=p.get('manual_range')
            single=len(x['bonuses'])==1
            if not e['fair']:
                reason='no estimate'
            elif rarity!='yellow' or not single:
                reason='rarity or bonus'
            elif e['confidence']!='High':
                reason='confidence'
            elif e['liquidity']!='Active':
                reason='liquidity'
            elif cap is None:
                reason='other'
            else:
                reason='supported'
            flags=['ranked',e['confidence'],'liquidity '+e['liquidity'],'gate '+reason]
            checks=dict(uid=x.get('uid'),minimal=kind=='Identified' and minimal==x,
                        timed=how=='Identified' and full==x,ambiguous=how=='Ambiguous',
                        complete=signature(x),fair=e['fair'],ranges=p.get('range'),supported=cap is not None,
                        below=cap and 0<x['price']<cap,at_or_above=cap and x['price']>=cap,
                        no_bid=cap and not x['price'],manual=manual is not None,interval=interval,
                        stale=overlay.issues(x,now),capital=p.get('binding'),zero=cap==0 or manual==0)
            flags.extend(k for k,v in checks.items() if v)
            counts.update(flags)
            for group in [rarity,'single' if single else 'multiple']+sorted({b['title'] for b in x['bonuses']}):
                groups[group].update(flags)
            tag='range' if interval else 'manual' if manual else 'below' if checks['below'] else 'above' if cap else ''
            if tag and sum(row[0]==tag for row in examples)<3:
                examples.append((tag,x['name'],rarity,x['price'],e['fair'],e['confidence'],
                                 e['liquidity'],cap or manual or interval))
            await asyncio.sleep(.035)
    return counts,groups,examples
