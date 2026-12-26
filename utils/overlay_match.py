"""Visible fields are research inputs. Only persisted identities can issue watch tickets."""
from utils import market_source, opportunity_store as db
from utils.coach_api import require
from utils.valuation import signature, dimensions, category

STATS = ('damage','accuracy','armour','quality')


def validate(row):
    require(isinstance(row,dict) and set(row)<=set('source auction uid name price ends seller rarity bonuses'.split()) | set(STATS))
    require(row.get('source') in ('auction','market'))
    require(row['source']=='auction' or not {'auction','ends','seller'} & row.keys())
    for k in ('auction','uid','price','ends'):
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
    if 'bonuses' in row:
        require(isinstance(row['bonuses'],list) and 1<=len(row['bonuses'])<=3)
        for b in row['bonuses']:
            require(isinstance(b,dict) and set(b)=={'title','value'} and isinstance(b['title'],str)
                    and b['title'].isprintable() and 0<len(b['title'].strip())<=50
                    and type(b['value']) in (int,float) and 0<b['value']<=10000)


def compatible(row,x):
    if row['name'].strip().casefold()!=x['name'].casefold():
        return False
    if any(x.get(k) is None or abs(x[k]-row[k])>.0051 for k in STATS if k in row):
        return False
    if 'rarity' in row and row['rarity']!=x.get('rarity'):
        return False
    if 'bonuses' in row and signature(row)!=signature(x):
        return False
    if 'ends' in row and abs(row['ends']-x['ends'])>60:
        return False
    if 'seller' in row:
        seller=market_source.seller_name(x['identity'],x['stamp'])
        if seller and seller.casefold()!=row['seller'].casefold():
            return False
    return True


def match(row,items):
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
    elif sum(k in row for k in STATS)>=2 and ('bonuses' in row or 'ends' in row):
        possible=[x for x in pool if compatible(row,x)]
        if len(possible)>1:
            return None,'Ambiguous'
        if possible:
            return possible[0],'Observation match'
    return None,'Attributes'


class Research:
    def __init__(self):
        self.models=None
        self.cache={}

    async def estimate(self,c,row,now):
        if not signature(row) or not dimensions(row) or 'rarity' not in row:
            return dict(label='Insufficient attributes')
        if self.models is None:
            self.models=await c.fetch("""
                SELECT DISTINCT lower(name) AS name,item_id,category FROM (
                    SELECT name,item_id,category FROM auction_facts WHERE sold
                    ORDER BY ended DESC,id DESC LIMIT 25000
                ) f WHERE item_id IS NOT NULL AND name IS NOT NULL
            """)
        models={(m['item_id'],category(m['category'])) for m in self.models
                if m['name']==row['name'].lower().strip()}
        if len(models)!=1:
            return dict(label='Ambiguous' if models else 'Unsupported model')
        item,kind=models.pop()
        if kind!=('armour' if 'armour' in row else 'weapon'):
            return dict(label='Unsupported equipment')
        key=(item,row['rarity'],signature(row),*(row.get(k) for k in STATS))
        if key not in self.cache:
            if len(self.cache)>=6:
                return dict(label='Research limit')
            target={k:row[k] for k in (*STATS,'name','rarity','bonuses') if k in row}
            target.update(item_id=item,category=kind,source='manual')
            self.cache[key]=await db.evaluate(c,target,now)
        e=self.cache[key]
        return dict(label='Attribute research' if e['fair'] else 'Insufficient evidence',
                    tone='amber' if e['fair'] else 'grey',fair=e['fair'],confidence=e['confidence'],
                    liquidity=e['liquidity'],count=e['matches'],category=kind,model=e['model'],
                    reasons=['Unverified identity. Research only.',*e['rationale']])
