"""Bounded public sale evidence. No pricing, policy decisions or provider requests."""
from collections import Counter, OrderedDict

from utils.valuation import DAY, MAX_ROWS, signature, match_tier
from utils.auction_analysis import EARLIEST

# Single-worker cache of immutable public rows. Never store a bid, owner or panel here.
_POOLS=OrderedDict()
STATS=('damage','accuracy','armour','quality')


async def pool(c,item,now,days,rarity,publication):
    key=publication,item,days,rarity
    shared=publication and 0<=now-publication<=1800
    cached=_POOLS.get(key) if shared else None
    if cached and 0<=now-cached[0]<300:
        _POOLS.move_to_end(key)
        return cached[1]
    rows=await c.fetch("""
        SELECT f.*,
            ARRAY(SELECT lower(b.title) FROM auction_bonus b WHERE b.auction_id=f.id ORDER BY slot) names,
            ARRAY(SELECT b.value FROM auction_bonus b WHERE b.auction_id=f.id ORDER BY slot) vals
        FROM (SELECT id,item_id,price,category,subtype,rarity,damage,accuracy,armour,quality,ended,uid
              FROM auction_facts WHERE sold AND item_id=$1 AND ended>=$2 AND ended<$3
              AND price>0 AND bids>0 AND ($5::text IS NULL OR lower(rarity)=$5)
              ORDER BY ended DESC,id DESC LIMIT $4) f ORDER BY ended DESC,id DESC
    """,item,max(EARLIEST,now-days*DAY),now,MAX_ROWS,rarity,timeout=2)
    if shared:
        _POOLS[key]=now,rows
        while len(_POOLS)>24:
            _POOLS.popitem(last=False)
    return rows


def describe(target,base,ranked,now,policy):
    """Show overlap and differences. Only exact, close peers enter the observed span."""
    wanted={b['title'].casefold():b.get('value') for b in target.get('bonuses',[])}
    rarity=(target.get('rarity') or '').lower()
    sig=signature(target) if target.get('complete') else ()
    axes=('armour',) if target.get('armour') else ('damage','accuracy')
    combined={s['id']:s for s in base}
    recent_model=set(combined)
    combined.update((s['id'],s) for s in ranked)
    rows=[]
    for aid,s in combined.items():
        if (aid==target.get('auction') or s['item_id']!=target['item_id'] or
                not max(EARLIEST,now-policy.days*DAY)<=s['ended']<now):
            continue
        if wanted and not wanted.keys()<=set(s['names']):
            continue
        bonuses=[dict(title=n,value=v) for n,v in zip(s['names'],s['vals'])]
        same=bool(rarity and (s['rarity'] or '').lower()==rarity)
        values=signature(dict(bonuses=bonuses))
        group='Model only' if not wanted else 'Bonus name only'
        if sig and values and [n for n,_ in sig]==[n for n,_ in values]:
            gap=max(abs(v-w) for (_,v),(_,w) in zip(sig,values))
            if gap==0:
                group='Exact bonus'
            elif gap<=1:
                group='Within 1 point'
        delta={k:round(s[k]-target[k],2) for k in STATS if s[k] is not None and target.get(k) is not None}
        distance=max((abs(delta.get(k,999)) for k in axes))
        tier=match_tier(target,dict(s,bonuses=bonuses),policy) if same and sig else None
        close=bool(group=='Exact bonus' and tier in (1,2) and distance<=policy.wide)
        rows.append(dict(id=aid,uid=s['uid'],ended=s['ended'],age=(now-s['ended'])//DAY,
                         price=s['price'],rarity=s['rarity'],bonuses=bonuses,group=group,
                         stats={k:s[k] for k in STATS if s[k] is not None},delta=delta,
                         same=same,close=close,tier=tier,base=aid in recent_model))
    def order(r):
        return (not r['close'],not r['same'],r['group']!='Exact bonus',r['group']!='Within 1 point',
                r['age']>90,max(abs(r['delta'].get(k,999)) for k in axes),-r['ended'])
    rows.sort(key=order)
    close=[r for r in rows if r['close']]
    original=[r for r in rows if r['base'] and r['same']]
    other=[r for r in rows if not r['same']]
    # Include a small original bonus-name group even when wider history has closer matches.
    chosen={r['id']:r for r in close[:7]+original[:5]+other[:2]+rows[:10]}
    examples=sorted(chosen.values(),key=order)[:16]
    repeated=Counter(r['uid'] for r in rows if r['uid'])
    for r in examples:
        r['repeat']=repeated[r['uid']]>1
    recent=[r for r in close if r['age']<180 and r['uid']]
    prices=[r['price'] for r in close]
    return dict(examples=examples,close=len(close),units=len({r['uid'] for r in close if r['uid']}),
                span=[min(prices),max(prices)] if len(prices)>1 else None,
                recent_units=len({r['uid'] for r in recent}),recent_floor=min(
                    (r['price'] for r in recent),default=None),last30=sum(r['age']<30 for r in close),
                original=len(original),other=len(other),near=sum(
                    r['same'] and r['group']=='Within 1 point' for r in rows))
