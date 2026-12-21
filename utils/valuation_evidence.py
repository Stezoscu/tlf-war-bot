"""Explainable evidence rules over the estimator's already-filtered sales."""
import os
from dataclasses import dataclass
from statistics import median

from utils.valuation import DAY, dimensions, signature


@dataclass(frozen=True)
class ResalePolicy:
    gross_pct: int = 85
    fee_bps: int = 300
    yellow_screen: bool = True

    def __post_init__(self):
        if (type(self.gross_pct) is not int or not 1 <= self.gross_pct <= 100
                or type(self.fee_bps) is not int or not 0 <= self.fee_bps <= 10000
                or type(self.yellow_screen) is not bool):
            raise ValueError('Invalid resale assumptions.')

    @classmethod
    def configured(cls):
        enabled = os.getenv('RESALE_YELLOW_SCREEN', '1')
        if enabled not in ('0', '1'):
            raise ValueError('Invalid resale screen setting.')
        return cls(int(os.getenv('RESALE_GROSS_PCT', '85')),
                   int(os.getenv('RESALE_FEE_BPS', '300')), enabled == '1')


@dataclass(frozen=True)
class Liquidity:
    label: str
    counts: tuple
    latest_days: float | None
    interval_days: float | None
    previous_30: int | None
    uid_gap_days: float | None
    supply: str | None
    partial: bool


@dataclass(frozen=True)
class Assessment:
    confidence: str
    reasons: tuple
    liquidity: Liquidity
    movement: str
    change: float | None
    policy: ResalePolicy | None
    gross: int | None
    net: int | None
    eligible: bool
    restriction: str
    version: str = 'evidence-v1'


def covered(result, days):
    return result.policy.days >= days and (
        result.pool_start is None or result.pool_start < result.cutoff - days * DAY)


def median_gap(timestamps):
    times = sorted(timestamps)
    if len(times) > 1:
        return median(b-a for a, b in zip(times, times[1:])) / DAY


def liquidity(result):
    dates = [r['ended'] for r in result.matches]
    ages = [(result.cutoff-t)/DAY for t in dates]
    counts = tuple(sum(age <= limit for age in ages) for limit in (7, 14, 30, 90))
    previous = sum(30 < age <= 60 for age in ages) if covered(result, 60) else None
    # A short or truncated lookback can establish activity, never absence.
    if counts[2] >= 5 and counts[1]:
        label = 'Active'
    elif counts[2] >= 2:
        label = 'Occasional'
    elif counts[3] and covered(result, 30):
        label = 'Thin'
    else:
        label = 'Unknown'
    supply = None
    if result.observation and not result.unreliable_source:
        supply = 'one observed ask' if result.observation['source'] == 'market' else 'one active auction'
    history = result.uid_sales
    gap = None
    if all(r.get('item_id') == result.target.get('item_id') for r in history):
        gap = median_gap([r['ended'] for r in history])
    return Liquidity(label, counts, min(ages, default=None), median_gap(dates),
                     previous, gap, supply, not covered(result, 90))


def movement(result):
    """Only tight, exact-value sales with direct stats in two complete windows."""
    if not covered(result, 60) or dimensions(result.target) == ('quality',):
        return 'Unknown', None
    current, previous = [], []
    for row in result.matches:
        age = (result.cutoff-row['ended'])/DAY
        if row['tier'] == 1 and age <= 60:
            (current if age <= 30 else previous).append(row['price'])
    if min(len(current), len(previous)) < 5:
        return 'Unknown', None
    now, before = median(current), median(previous)
    label = 'Falling' if now*10 <= before*9 else 'Rising' if now*10 >= before*11 else 'Steady'
    return label, now/before-1


def confidence(result, trend):
    if result.value is None:
        return 'Insufficient', ('no supported fair value',)
    reasons = []
    if result.unreliable_source:
        reasons.append('unreliable source or UID')
    if len({r.get('uid') for r in result.matches if r.get('uid')}) < 2:
        reasons.append('insufficient distinct UIDs')
    if any(r.get('item_id') != result.target.get('item_id') for r in result.uid_sales):
        reasons.append('UID item mismatch')
    if result.target['rarity'].lower() == 'red' or len(signature(result.target)) != 1:
        reasons.append('sparse rarity or bonus history')
    if dimensions(result.target) == ('quality',):
        reasons.append('quality proxy')
    if not result.recent:
        reasons.append('no match in 30d')
    if result.upper > 2*result.lower:
        reasons.append('unstable price spread')
    if trend == 'Falling':
        reasons.append('falling prices')
    weak = bool(reasons)
    if len(result.matches) < 10:
        reasons.append('under 10 sales')
    if result.effective < 5:
        reasons.append('effective n below 5')
    if result.tier == 3:
        reasons.append('approximate bonuses')
    if 2*result.lower >= result.upper and 5*result.upper > 8*result.lower:
        reasons.append('wide price spread')
    if trend == 'Rising':
        reasons.append('rising prices')
    if weak or result.effective < 5 or result.tier == 3:
        return 'Low', tuple(reasons)
    if reasons:
        return 'Moderate', tuple(reasons)
    return 'High', ('recent exact bonuses, similar stats and limited spread',)


def assess(result, settings=None):
    activity = liquidity(result)
    trend, change = movement(result)
    level, reasons = confidence(result, trend)
    gross = net = None
    rarity = (result.target.get('rarity') or '').lower()
    try:
        settings = settings or ResalePolicy.configured()
    except ValueError:
        restriction = 'invalid resale settings'
    else:
        if level != 'High':
            restriction = 'requires High confidence'
        elif activity.label != 'Active':
            restriction = 'requires Active liquidity'
        else:
            gross = result.value * settings.gross_pct // 100
            net = gross * (10000-settings.fee_bps) // 10000
            restriction = '' if settings.yellow_screen else 'screen disabled'
    if rarity != 'yellow' or len(signature(result.target)) != 1:
        rule = 'orange manual review' if rarity == 'orange' else 'unsupported rarity or bonus set'
        restriction = ', '.join(filter(None, (rule, restriction)))
    return Assessment(level, reasons, activity, trend, change, settings, gross, net,
                      gross is not None and not restriction, restriction)
