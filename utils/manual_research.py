"""Manual auction overlay only. Cache equipment predictions, never account limits or bids."""
from functools import lru_cache
import json
from pathlib import Path
import time

from utils.bid_guidance import capital_binds
from utils.manual_model import features, predict, bucket
from utils.opportunity import policy, resale_ceiling
from utils.valuation import DAY, signature
from utils.valuation_evidence import ResalePolicy


@lru_cache(maxsize=1)
def fitted():
    return json.loads(Path(__file__).with_name('manual_fit.json').read_text(encoding='utf8'))


def identity(x):
    return (x.get('item_id'), (x.get('rarity') or '').lower(), signature(x),
            tuple(x.get(k) for k in ('damage','accuracy','armour','quality')))


@lru_cache(maxsize=2048)
def score(key):
    item, rarity, sig, stats = key
    if len(sig) not in (1,2) or len(set(n for n,v in sig)) != len(sig):
        return None
    m = fitted()
    try:
        groups, axes, n, combo = inputs = features(m,item,rarity,sig,stats)
        if m['support'].get(combo,0)<5 or combo not in m['established']:
            return None
        g = bucket(rarity,len(sig),n)
        cal = m['calibration'][g]
        value = predict(m,inputs)
        recent = m['centres'].get(groups[10],[0])[0]
        return dict(value=value, group=g, history=n, recent=recent, error=cal['mae'],
                    samples=cal['n'], low=int(value*cal['lo']), high=int(value*cal['hi']),
                    floor=cal['lo'], cutoff=m['cutoff'])
    except (KeyError,ValueError,TypeError,OverflowError):
        return None


def prepare(rows):
    start = time.monotonic()
    eligible = [x for x in rows.values() if (x.get('rarity') or '').lower() in ('yellow','orange','red')]
    estimates = sum(score(identity(x)) is not None for x in eligible)
    return len(eligible), estimates, round(1000*(time.monotonic()-start),2)


def maintenance(now):
    age=(now-fitted()['cutoff'])/DAY
    if age>60:
        return 'expired'
    if age>=45:
        return 'compare'
    return 'prepare' if age>=30 else 'current'


def manual(x, settings, now, verified):
    if x.get('conflict') or x.get('error'):
        return None
    evidence = score(identity(x))
    if not evidence or not 0<=now-evidence['cutoff']<=60*DAY:
        return None
    out = dict(evidence)
    # Reserve a maximum for confirmed displayed bids and recent joint evidence.
    if verified and evidence['recent']>=3:
        try:
            terms = ResalePolicy.configured()
        except ValueError:
            return out
        pct = min(terms.gross_pct*10, round(evidence['floor']*1000))
        net = evidence['value']*pct//1000*(10000-terms.fee_bps)//10000
        p = policy(settings.get('policy',{}))
        out.update(maximum=resale_ceiling(p,net),binding=capital_binds(p,net),
                   resale=pct/10,fee=terms.fee_bps/100)
    return out
