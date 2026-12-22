"""Indicative funding equivalents. Keep the ratio and the applicable rates."""
import os
import time
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, localcontext


@dataclass(frozen=True)
class Conversion:
    dollars: int
    dollars_per_pack: int
    gbp_per_25: Decimal
    calculated_at: int
    packs: Decimal
    whole: int
    gbp: Decimal
    whole_gbp: Decimal


def convert(dollars, *, now=None, rates=None):
    if type(dollars) is not int or not 0 <= dollars < 2**63:
        raise ValueError('Use a nonnegative integer Torn dollar amount.')
    try:
        rates = rates or {}
        rate = int(rates.get('dollars',os.getenv('VALUATION_DP_DOLLARS', '23500000')))
        gbp = Decimal(rates.get('gbp',os.getenv('VALUATION_GBP_PER_25', '77.17')))
        if not (0 < rate < 2**63 and gbp.is_finite() and Decimal('0.01') <= gbp <= 1000000):
            raise ValueError()
    except (InvalidOperation, ValueError):
        raise ValueError('Currency rates unavailable. Check valuation configuration.') from None
    with localcontext() as ctx:
        ctx.prec = 48
        whole = (dollars + rate - 1) // rate
        return Conversion(dollars, rate, gbp, int(time.time()) if now is None else now,
                          Decimal(dollars)/rate, whole, dollars*gbp/(25*rate), whole*gbp/25)
