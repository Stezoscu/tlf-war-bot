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
    # 0.13.7 could leave an unterminated "(Very" after stripping Common and the count.
    name=' '.join(name.split())
    return re.sub(r'(?:\s+|\s*\(\s*)(?:(?:(?:very )?(?:uncommon|common|rare)|in circulation)\s*[:#]?\s*[\d,]+|[\d,]+\s+in circulation)\s*\)?$|\s+\(very$', '',name,flags=re.I).strip()


def model_key(name):
    # Punctuation variants are candidates, never sufficient identity evidence.
    return re.sub(r"[\s.'’\u2010-\u2015-]+",'',clean_name(name).casefold())


async def catalogue(c):
    # One seek per known sold model via auction_by_item. Include infrequent equipment
    # without scanning all historical sales or relying on a recent global sample.
    return await c.fetch('''
        WITH RECURSIVE ids(item_id) AS (
            SELECT min(item_id) FROM auction_facts WHERE sold AND item_id>0
            UNION ALL
            SELECT (SELECT min(item_id) FROM auction_facts WHERE sold AND item_id>ids.item_id)
            FROM ids WHERE item_id IS NOT NULL
        )
        SELECT DISTINCT item_id,m.name,m.category FROM ids CROSS JOIN LATERAL (
            SELECT name,category FROM auction_facts
            WHERE sold AND item_id=ids.item_id AND name IS NOT NULL
            ORDER BY ended DESC,id DESC LIMIT 4
        ) m
    ''',timeout=1)


def locate(index,row,items,now):
    # Preserve ordinary matching, including all explicit auction and UID conflicts.
    pool=index.candidates(row,items,now)
    x,kind=match(row,pool,now)
    if row['source']!='auction':
        return x,kind,{}
    if x or kind!='Attributes' or row.keys() & {'auction','uid'}:
        return x,kind,dict(catalogue_status='matched' if x else kind)
    supplied=row.get('item_id')
    wanted=model_key(row['name'])
    models=set(index.models)|set(index.targets)
    models.update(v['item_id'] for v in items.values() if v['source']=='auction' and v.get('item_id'))
    options=set()
    for item in models:
        for v in index.scope(item,now)[1].values():
            if v.get('name') and (item==supplied or model_key(v['name'])==wanted):
                options.add((item,v['name']))
    for v in items.values():
        if (v['source']=='auction' and v.get('item_id') and v.get('name') and
                (v['item_id']==supplied or model_key(v['name'])==wanted)):
            options.add((v['item_id'],v['name']))
    info=dict(catalogue_candidates=[dict(item_id=i,name=n) for i,n in sorted(options)[:4]])
    if not options:
        return None,kind,dict(info,catalogue_status='absent from active observations')
    aligned={(i,n) for i,n in options if model_key(n)==wanted and supplied in (i,None)}
    if len(aligned)==1:
        item,name=next(iter(aligned))
        canonical=dict(row,item_id=item,name=name)
        x,kind=match(canonical,index.candidates(canonical,items,now),now)
        return x,kind,dict(info,catalogue_status='normalised' if name!=row['name'] else 'model matched')
    # Disagreement: consider both sides, including possible ambiguous counterparts.
    # Require independent seller, combat stats and either bonus or end evidence.
    info['catalogue_status']='catalogue conflict'
    if not supplied or not any(model_key(n)==wanted for _,n in options) or not row.keys() & {'seller','seller_id'} or not (
            ('damage' in row and 'accuracy' in row) or ('armour' in row and 'quality' in row)):
        return None,kind,info
    if not (signature(row) or row.get('ends') or row.get('approx')):
        return None,kind,info
    hits=[]
    for item,name in options:
        canonical=dict(row,item_id=item,name=name)
        candidates=[v for v in index.candidates(canonical,items,now) if v.get('item_id')==item]
        found,status=match(canonical,candidates,now)
        if status=='Ambiguous':
            return None,status,dict(info,catalogue_status='ambiguous')
        if found:
            hits.append((found,status))
    if len(hits)>1:
        return None,'Ambiguous',dict(info,catalogue_status='ambiguous')
    if hits and hits[0][1]=='Identified':
        return hits[0][0],'Identified',dict(info,catalogue_status='corroborated correction')
    return None,kind,info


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
            self.models=await catalogue(c)
        key=model_key(row['name'])
        return {(m['item_id'],category(m['category'])) for m in self.models
                if model_key(m['name'])==key and row.get('item_id',m['item_id'])==m['item_id']}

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
