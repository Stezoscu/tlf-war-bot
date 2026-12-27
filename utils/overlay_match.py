"""Visible fields are research inputs. Only persisted identities can issue watch tickets."""
import re
from math import ceil

from utils import sparse_sales, market_source, opportunity_store as db, strategy
from utils.coach_api import require
from utils.valuation import signature, category, Policy
from utils.opportunity import policy, resale_ceiling
from utils.bid_guidance import guidance, peers
from utils.manual_research import manual

STATS = ('damage','accuracy','armour','quality')


def clean_name(name):
    return re.sub(r'\s*\(?\s*(?:uncommon|common|in circulation)\s*[:#]?\s*[\d,]+\s*\)?\s*$', '',name,flags=re.I).strip()


def validate(row):
    require(isinstance(row,dict) and set(row)<=set('source auction uid name price ends seller seller_id approx rarity bonuses item_id complete'.split()) | set(STATS))
    require(row.get('source') in ('auction','market'))
    require(row['source']=='auction' or not {'auction','ends','seller','seller_id','approx'} & row.keys())
    for k in ('auction','uid','price','ends','item_id','seller_id','approx'):
        if k in row:
            require(type(row[k]) is int and 0<row[k]<2**53)
    for k in ('name','seller'):
        if k=='name' or k in row:
            require(isinstance(row[k],str) and row[k].isprintable() and 0<len(row[k].strip())<=100)
    for k in STATS:
        if k in row:
            require(type(row[k]) in (float,int) and 0<row[k]<=10000)
    require('armour' not in row or not {'damage','accuracy'} & row.keys())
    require('rarity' not in row or row['rarity'] in ('yellow','orange','red'))
    require(type(row.get('complete',False)) is bool)
    if 'bonuses' in row:
        require(isinstance(row['bonuses'],list) and 1<=len(row['bonuses'])<=3)
        for b in row['bonuses']:
            require(isinstance(b,dict) and set(b)=={'title','value'} and isinstance(b['title'],str)
                    and b['title'].isprintable() and 0<len(b['title'].strip())<=50
                    and (b.get('value') is None or type(b['value']) in (int,float) and 0<b['value']<=10000))


def compatible(row,x):
    if 'item_id' in row and row['item_id']!=x.get('item_id'):
        return False
    if row['name'].strip().casefold()!=x['name'].casefold():
        return False
    if any(x.get(k) is None or abs(x[k]-row[k])>.0051 for k in STATS if k in row):
        return False
    if 'rarity' in row and row['rarity']!=x.get('rarity'):
        return False
    if 'bonuses' in row:
        known=signature(x)
        if row.get('complete') and len(row['bonuses'])!=len(known):
            return False
        for b in row['bonuses']:
            if not any(n==b['title'].strip().casefold() and b.get('value') in (None,v) for n,v in known):
                return False
    if 'ends' in row and abs(row['ends']-x['ends'])>60:
        return False
    if 'seller' in row or 'seller_id' in row:
        seller,sid=market_source.seller_info(x['identity'],x['stamp'])
        if sid and 'seller_id' in row and row['seller_id']!=sid:
            return False
        if seller and 'seller' in row and seller.casefold()!=row['seller'].casefold():
            return False
    return True


def strong(row,x):
    seller,sid=market_source.seller_info(x['identity'],x['stamp'])
    known=bool((sid and row.get('seller_id')==sid) or
               (seller and seller.casefold()==row.get('seller','').casefold()))
    stats=('accuracy' in row and 'damage' in row) or ('armour' in row and 'quality' in row)
    end='ends' in row or ('approx' in row and abs(x['ends']-row['approx'])<=180)
    if 'approx' in row and not end:
        return False
    bonus=bool(signature(row))
    # Price can corroborate a single seller + item + armour match, never resolve a tie.
    same_bid=bool(row.get('item_id') and row.get('price') and row['price']==x['price'])
    return (known and (stats or ('armour' in row and (end or bonus or same_bid)) or (end and bonus))) or (
        stats and end and bonus and not ('seller' in row or 'seller_id' in row))


def match(row,items,now=None):
    direct='auction' in row or 'uid' in row
    pool=[x for x in items if x['source']==row['source'] and
          ('auction' not in row or row['auction']==x['identity']) and
          ('uid' not in row or row['uid']==x.get('uid'))]
    if direct:
        if not pool and any(x['source']==row['source'] and (
                row.get('auction')==x['identity'] or row.get('uid') and row['uid']==x.get('uid')) for x in items):
            return None,'Identity conflict'
        if pool and (len(pool)>1 or not compatible(row,pool[0])):
            return None,'Ambiguous' if len(pool)>1 else 'Identity conflict'
        if pool:
            return pool[0],'Verified'
    elif row['source']=='auction' and any(k in row for k in ('seller','seller_id','ends','approx','bonuses')):
        possible=[x for x in pool if (now is None or x['ends']>now and 0<=now-x['stamp']<=1800)
                  and compatible(row,x)]
        if len(possible)>1:
            return None,'Ambiguous'
        if possible:
            if not possible[0].get('error') and not possible[0].get('conflict') and strong(row,possible[0]):
                return possible[0],'Identified'
            return possible[0],'Observation match'
    return None,'Attributes'


class Research:
    """Bound model and sale retrieval per batch. Unknown bonuses are unconstrained."""
    def __init__(self,settings,publication=0):
        self.publication=publication
        self.settings=settings
        self.policy=Policy.configured()
        self.models=None
        self.cache={}
        self.sales={}

    async def history(self,c,item,now,rarity=None):
        key=item,rarity
        if key not in self.sales:
            self.sales[key]=await sparse_sales.pool(c,item,now,self.policy.days,rarity,self.publication)
        return self.sales[key]

    async def details(self,c,row,item,now,base=()):
        if row['source']!='auction' or not row.get('bonuses'):
            return None
        rarity=(row.get('rarity') or '').lower()
        ranked=await self.history(c,item,now,rarity) if rarity else ()
        return sparse_sales.describe(dict(row,item_id=item),base,ranked,now,self.policy)

    async def estimate(self,c,row,now,*,range_only=False):
        if range_only and row.get('item_id') and row.get('category'):
            # Only the verified observation path supplies range_only.
            models={(row['item_id'],category(row['category']))}
        else:
            models=await self.resolve(c,row)
        return await self.assess(c,row,now,models,range_only)

    async def resolve(self,c,row):
        if self.models is None:
            self.models=await c.fetch("""
                SELECT DISTINCT lower(name) AS name,item_id,category FROM (
                    SELECT name,item_id,category FROM auction_facts WHERE sold
                    ORDER BY ended DESC,id DESC LIMIT 25000
                ) f WHERE item_id IS NOT NULL AND name IS NOT NULL
            """)
        return {(m['item_id'],category(m['category'])) for m in self.models
                if m['name']==row['name'].lower().strip() and row.get('item_id',m['item_id'])==m['item_id']}

    async def assess(self,c,row,now,models,range_only):
        if len(models)!=1:
            return dict(label='Ambiguous' if models else 'Model unresolved')
        item,kind=models.pop()
        if kind not in ('weapon','armour') or (kind=='weapon' and 'armour' in row) or (
                kind=='armour' and ('damage' in row or 'accuracy' in row)):
            return dict(label='Unsupported equipment')
        required=['armour'] if kind=='armour' else ['damage','accuracy']
        missing=[k for k in required+['rarity'] if k not in row]
        if not signature(row):
            missing.append('bonus values')
        if not row.get('complete'):
            missing.append('confirmed bonus list')
        reasons=['Identity unresolved. No watch or automatic eligibility.']
        data=dict(item_id=item,category=kind,reasons=reasons,missing=missing,tone='grey')
        visible={k:v for k,v in row.items() if k not in ('auction','uid')}
        data['personal_interest']=bool(strategy.plans(dict(visible,category=kind),self.settings))
        if missing:
            reasons.append('Missing '+', '.join(missing))
        if not missing and not range_only:
            key=(item,row['rarity'],signature(row),*(row.get(k) for k in STATS))
            if key not in self.cache and len(self.cache)<6:
                target={k:row[k] for k in (*STATS,'name','rarity','bonuses') if k in row}
                target.update(item_id=item,category=kind,source='manual')
                self.cache[key]=await db.evaluate(c,target,now)
            e=self.cache.get(key)
            if e and e['fair']:
                data.update(label='Attribute valuation',level=2,tone='amber',fair=e['fair'],
                            confidence=e['confidence'],liquidity=e['liquidity'],count=e['matches'],model=e['model'])
                reasons.extend(e['rationale'])
                if e['supported'] and e['net'] is not None:
                    p=policy(self.settings.get('policy',{}))
                    data.update(ceiling=resale_ceiling(p,e['net']),net=e['net'])
                    if row.get('price'):
                        cost=row['price']+p['cost']
                        data.update(profit=e['net']-cost,roi=100*(e['net']-cost)/cost)
                else:
                    reasons.append(e['restriction'] or 'Resale unsupported')
                guidance(data,row,self.settings,complete=True,blocked=e.get('conflict'))
                if row['source']=='auction':
                    data.update(label='Worth researching',price_verified=bool(row.get('price')))
                data['research']=await self.details(c,row,item,now)
                return data
            # Full visible attributes can support research during index warm-up.
            # This cannot establish a listing, a verified bid or a watch ticket.
            if (row['source']=='auction' and row.get('quality') and e and not e.get('conflict')
                    and not row.keys() & {'auction','uid'}):
                try:
                    data['prediction']=manual(dict(row,item_id=item),self.settings,now,False)
                except (OSError,ValueError,KeyError):
                    data['temporary']=True
            reasons.append('Insufficient comparable evidence' if e else 'Full estimate batch limit')
        sales=[s for s in await self.history(c,item,now) if s['id']!=row.get('auction')]
        data['research']=await self.details(c,row,item,now,sales)
        wanted={b['title'].strip().casefold():b.get('value') for b in row.get('bonuses',[])}
        groups={3:[],4:[],5:[]}
        for sale in sales:
            if 'rarity' in row and (sale['rarity'] or '').lower()!=row['rarity']:
                continue
            groups[5].append(sale['price'])
            have=dict(zip(sale['names'],sale['vals']))
            if wanted and wanted.keys()<=have.keys():
                groups[4].append(sale['price'])
                if signature(row) and wanted.items()<=have.items() and (
                        not row.get('complete') or len(have)==len(wanted)):
                    groups[3].append(sale['price'])
        for level,prices in groups.items():
            if len(prices)<self.policy.minimum:
                continue
            prices.sort()
            basis={3:'Observed bonus values',4:'Bonus names only',5:'Model only'}[level]
            reasons.extend([basis+'. Other stats and bonuses may differ.',
                            'Historical middle 50% only. No supported ceiling.'])
            if level==3 and not missing and row['source']=='auction':
                data.update(peers(sales,row,now,self.policy.minimum))
                data['price_verified']=bool(row.get('price'))
                guidance(data,row,self.settings,complete=True)
            useful=bool(data.get('manual_range'))
            return dict(data,label='Worth researching' if useful else 'Insufficient evidence',
                        level=level,count=len(prices),tone='amber' if useful else 'grey',
                        basis=basis,range=[prices[ceil(len(prices)*q)-1] for q in (.25,.75)])
        return dict(data,label='Historical evidence insufficient',count=len(groups[5]))
