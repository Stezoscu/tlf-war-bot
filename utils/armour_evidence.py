"""Armour planning context. No writes or inferred personal limits."""
from collections import Counter, defaultdict
from statistics import median, quantiles

from utils import opportunity_store as db, planning, trading_ledger as ledger
from utils.opportunity import personal_limit, fresh, policy
from utils.valuation_queries import BONUSES, decode, value_target

# Verified from completed sales, ordered consistently across the three sets.
PIECES = {
    'head': ((1355,'Vanguard Respirator'),(670,'Delta Gas Mask'),(675,'Marauder Face Mask')),
    'body': ((1356,'Vanguard Body'),(671,'Delta Body'),(676,'Marauder Body')),
    'legs': ((1357,'Vanguard Pants'),(672,'Delta Pants'),(677,'Marauder Pants')),
    'feet': ((1358,'Vanguard Boots'),(673,'Delta Boots'),(678,'Marauder Boots')),
    'hands': ((1359,'Vanguard Gloves'),(674,'Delta Gloves'),(679,'Marauder Gloves')),
}


ALTERNATIVES = {
    'head': ((665,'Assault Helmet'),(660,'Dune Helmet'),(655,'Riot Helmet')),
    'body': ((666,'Assault Body'),(661,'Dune Vest'),(656,'Riot Body')),
    'legs': ((667,'Assault Pants'),(662,'Dune Pants'),(657,'Riot Pants')),
    'feet': ((668,'Assault Boots'),(663,'Dune Boots'),(658,'Riot Boots')),
    'hands': ((669,'Assault Gloves'),(664,'Dune Gloves'),(659,'Riot Gloves')),
}


def describe(rows):
    if not rows:
        return None,'No ranked sales in the search window.'
    prices=[r['price'] for r in rows]
    q1=int(quantiles(prices,n=4,method='inclusive')[0]) if len(prices)>=4 else None
    rarities=Counter(r['rarity'] for r in rows)
    stats=defaultdict(list)
    for row in rows:
        for b in row['bonuses']:
            stats[b['title']].append(b.get('value'))
    lines=[f"{len(rows)} ranked sales · median T${int(median(prices)):,} · "+
           (f"lower quartile T${q1:,}" if q1 else 'too few for quartile'),
           'Rarity · '+', '.join(f"{k} {v}" for k,v in rarities.items())]
    for name,values in sorted(stats.items(),key=lambda item:-len(item[1]))[:5]:
        known=[v for v in values if v is not None]
        spread=f" · {min(known):g}–{max(known):g}, median {median(known):g}" if known else ''
        lines.append(f"{name} ×{len(values)}{spread}")
    lines.append('Latest · '+' / '.join(f"#{x['id']} T${x['price']:,} <t:{x['ended']}:d>" for x in rows[:3]))
    return q1,'\n'.join(lines)


async def evidence(c,owner,slot,now,alternatives=False):
    if slot not in PIECES:
        raise ValueError('Choose an armour slot.')
    settings,_=await db.profile(c,owner)
    capital=policy(settings.get('policy',{}))['capital']
    profit,_=planning.results(await ledger.positions(c,owner),now,capital)
    funds=max(0,profit)*settings.get('goal_pct',0)//100
    def cost(value):
        return planning.money(value,settings.get('goal_rates'))
    items=await db.observations(c)
    lines=['90 days · latest 100 confirmed ranked sales per piece. Mixed stats and rarities. '
           'The lower quartile is a research reference only. Compare alternatives individually. '
           'Funding uses allocated realised gains only. Check that funds remain unspent.']
    pieces=ALTERNATIVES if alternatives else PIECES
    for item,name in pieces[slot]:
        rows=await c.fetch(f"""SELECT f.*,{BONUSES} AS bonuses FROM (
                SELECT * FROM auction_facts WHERE item_id=$1 AND sold AND price>0
                AND ended>=$2 AND ended<$3 AND lower(rarity) IN ('yellow','orange','red')
                ORDER BY ended DESC,id DESC LIMIT 100
            ) f ORDER BY ended DESC,id DESC""",item,now-90*86400,now,timeout=2)
        sales=[decode(r) for r in rows if (r['name'] or '').casefold()==name.casefold()]
        q1,summary=describe(sales)
        asks=sorted([x for x in items.values() if x['source']=='market' and x['item_id']==item
                     and fresh(x,now) and x['price']>0],key=lambda x:x['price'])
        lineset=[f"**{name}**",summary]
        if asks:
            x=asks[0]
            lineset.append(f"{len(asks)} cached asks · lowest {cost(x['price'])} · {now-x['stamp']}s old · UID {x.get('uid')}")
        else:
            lineset.append('No fresh watched asks. Coverage may be incomplete.')
        representative=asks[0] if asks else sales[0] if sales else None
        if representative:
            v=await value_target(c,representative,cutoff=now,exclude=None if asks else representative['id'])
            a=v.assess()
            lineset.append(('Lowest ask' if asks else 'Latest sold piece')+
                           f" · valuation confidence {a.confidence} · {a.liquidity.label} · {len(v.matches)} comparables")
        else:
            lineset.append('Insufficient valuation evidence.')
        rule=settings.get('rules',{}).get(name.casefold(),{})
        limit=personal_limit(rule,settings)
        target=rule.get('target')
        lineset.append(f"Configured target {target or 'unset'} · effective maximum {limit if limit is not None else 'unset'}")
        if target or q1:
            lineset.append(('At target' if target else 'At lower quartile')+' · '+cost(target or q1)+
                           ' · remaining '+cost(max(0,(target or q1)-funds)))
        lines.append('\n'.join(lineset))
    return lines
