"""Deterministic completed-sale estimator. Inputs are normalised equipment records."""
import math
import os
from dataclasses import dataclass
from statistics import median, quantiles

from utils.auction_analysis import EARLIEST, integer, number

DAY = 86400
MAX_ROWS = 500
TIERS = ('exact bonuses / tight stats', 'exact bonuses / wider stats',
         'near bonus values / wider stats')


@dataclass(frozen=True)
class Policy:
    days: int = 365
    half_life: int = 30
    minimum: int = 5
    tight: float = 1
    wide: float = 3
    quality_tight: float = 5
    quality_wide: float = 12
    bonus_gap: float = 1
    bonus_fraction: float = .10
    similarity: tuple = (1, .75, .5)
    version: str = 'sales-v1.1'

    def __post_init__(self):
        if not (1 <= self.half_life <= 730 and 30 <= self.days <= 1095
                and 3 <= self.minimum <= 100):
            raise ValueError('Invalid valuation settings.')

    @classmethod
    def configured(cls):
        try:
            return cls(*(int(os.getenv('VALUATION_'+k,default)) for k,default in
                         [('DAYS',365),('HALF_LIFE',30),('MINIMUM',5)]))
        except ValueError:
            raise ValueError('Invalid valuation settings.') from None


@dataclass
class Estimate:
    policy: Policy
    cutoff: int
    target: dict
    matches: list
    uid_sales: list
    notes: list
    tier: int = 0
    effective: float = 0
    recent: int = 0
    value: int = None
    lower: int = None
    upper: int = None
    distribution: tuple = None
    baseline: float = None
    observation: dict = None
    oldest: int = None
    newest: int = None
    pool_start: int = None
    unreliable_source: bool = False

    def assess(self, settings=None):
        """Evaluate the final evidence, including any live or UID context."""
        from utils.valuation_evidence import assess
        return assess(self, settings)

    @property
    def difference(self):
        if self.observation and self.value is not None:
            return self.observation['price'] - self.value


def signature(row):
    result = []
    for b in row.get('bonuses') or []:
        title = (b.get('title') or '').strip().casefold()
        value = number(b.get('value'))
        if not title or value is None:
            return ()
        result.append((title,value))
    return tuple(sorted(result))


def dimensions(row):
    if number(row.get('armour')) is not None:
        return ('armour',)
    if all(number(row.get(k)) is not None for k in ('damage','accuracy')):
        return ('damage','accuracy')
    if number(row.get('quality')) is not None:
        return ('quality',)
    return ()


def category(value):
    label = (value or '').casefold()
    if label in ('primary','secondary','melee','weapon'):
        return 'weapon'
    if label in ('armor','armour','defensive','defensive item'):
        return 'armour'
    return label


def match_tier(target, sale, policy):
    if target['item_id'] != sale.get('item_id') or target['rarity'].casefold() != (sale.get('rarity') or '').casefold():
        return None
    for field in ('category','subtype'):
        if target.get(field) and sale.get(field) and category(target[field]) != category(sale[field]):
            return None
    a, b = signature(target), signature(sale)
    if not a or len(a)!=len(b):
        return None
    near = False
    for (name,x),(other,y) in zip(a,b):
        if name!=other or abs(x-y)>min(policy.bonus_gap, abs(x)*policy.bonus_fraction):
            return None
        near |= x!=y
    axes = dimensions(target)
    if not axes or any(number(sale.get(k)) is None for k in axes):
        return None
    gap = max(abs(target[k]-sale[k]) for k in axes)
    tight,wide = ((policy.quality_tight,policy.quality_wide) if axes==('quality',)
                  else (policy.tight,policy.wide))
    if gap>wide:
        return None
    return 3 if near else (1 if gap<=tight else 2)


def eligible(row, cutoff, exclude=None, *, known=False):
    return (row.get('sold') is True and integer(row.get('id')) and row['id']!=exclude
            and integer(row.get('price')) and integer(row.get('bids'))
            and integer(row.get('ended')) and EARLIEST<=row['ended']<cutoff
            and (not known or (integer(row.get('seen')) and row['seen']<cutoff)))


def weighted_price(ordered, fraction):
    threshold = math.fsum(r['weight'] for r in ordered)*fraction
    cumulative = 0
    for row in ordered:
        cumulative += row['weight']
        if cumulative>=threshold:
            return row['price']
    return ordered[-1]['price']


def estimate(target, sales, cutoff, *, policy=None, exclude=None, known=False, uid_sales=()):
    p = policy or Policy()
    result = Estimate(p,cutoff,target,[],[],[])
    uid = target.get('uid')
    history = {s['id']:s for s in uid_sales if uid and s.get('uid')==uid
               and eligible(s,cutoff,exclude,known=known)}
    pool = {}
    for s in sales:
        if not eligible(s,cutoff,exclude,known=known):
            continue
        if uid and s.get('uid')==uid:
            history[s['id']] = s
        if s['ended']>=cutoff-p.days*DAY and s.get('item_id')==target.get('item_id') and (
                s.get('rarity') or '').casefold()==(target.get('rarity') or '').casefold():
            pool[s['id']] = s
    def newest(rows):
        return sorted(rows,key=lambda r:(r['ended'],r['id']),reverse=True)
    result.uid_sales = newest(history.values())[:5]
    if any(s.get('item_id')!=target.get('item_id') for s in result.uid_sales):
        result.notes.append('UID has conflicting item records.')
    if not target.get('item_id') or not signature(target) or not dimensions(target) or (
            target.get('rarity') or '').casefold() not in ('yellow','orange','red'):
        result.notes.append('Need item ID, ranked rarity, valued bonuses and equipment stats or quality.')
        return result
    if category(target.get('category')) not in ('','weapon','armour'):
        result.notes.append('Only ranked weapons and armour are supported.')
        return result
    if dimensions(target)==('quality',):
        result.notes.append('Quality proxy only. Direct stats incomplete.')
    ordered_pool = newest(pool.values())
    if len(pool)>MAX_ROWS:
        result.pool_start = ordered_pool[MAX_ROWS]['ended']
        result.notes.append('Candidate pool capped at newest 500 item and rarity sales.')
    candidates = []
    for s in ordered_pool[:MAX_ROWS]:
        tier = match_tier(target,s,p)
        if tier:
            weight = p.similarity[tier-1]*2**(-(cutoff-s['ended'])/(DAY*p.half_life))
            candidates.append(dict(s,tier=tier,weight=weight))
    if len(candidates)>=p.minimum:
        result.baseline = median(r['price'] for r in candidates[:10])
    for tier in range(1,4):
        rows = [r for r in candidates if r['tier']<=tier]
        weights = [r['weight'] for r in rows]
        result.effective = sum(weights)**2/sum(w*w for w in weights) if rows else 0
        result.matches, result.tier = rows,tier
        if len(rows)>=p.minimum and result.effective>=min(3,p.minimum-1):
            break
    result.recent = sum(r['ended']>=cutoff-30*DAY for r in rows)
    if rows:
        result.newest, result.oldest = rows[0]['ended'],rows[-1]['ended']
    if len(rows)>1:
        result.distribution = tuple(quantiles([r['price'] for r in rows],n=4,method='inclusive'))
    if not result.recent:
        result.notes.append('No comparable sales in 30 days.')
    if len(rows)<p.minimum or result.effective<min(3,p.minimum-1):
        result.notes.append('Too few comparable sales or concentrated weights.')
        return result
    ordered = sorted(rows,key=lambda r:r['price'])
    result.lower,result.value,result.upper = [weighted_price(ordered,q) for q in (.1,.5,.9)]
    if len(rows)<10 or result.effective<5:
        result.notes.append('Weak evidence: small or concentrated sample.')
    if target['rarity'].lower()=='red' or len(signature(target))>1:
        result.notes.append('Weak validation for red or multi-bonus equipment.')
    if result.upper>2*result.lower:
        result.notes.append('Wide price spread.')
    return result
