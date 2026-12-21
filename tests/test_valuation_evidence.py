"""Evidence rules only use confirmed sales from the existing estimator."""
import asyncio
from unittest.mock import AsyncMock

import pytest

from commands.valuation import render
from utils.currency import convert
from utils.valuation import DAY, Policy, estimate
from utils.valuation_evidence import ResalePolicy
from utils.valuation_queries import value_target

NOW = 1797875837
ITEM = dict(item_id=23, rarity='yellow', damage=46, accuracy=69, category='Weapon',
            bonuses=[dict(title='Warlord', value=15)])


def sales(ages=range(1, 11), price=100_000_000, **kwargs):
    return [dict(ITEM, **kwargs, id=i, sold=True, bids=2, price=price,
                 ended=NOW-age*DAY, uid=200+i) for i, age in enumerate(ages, 1)]


def test_assumed_proceeds_and_currency():
    r = estimate(ITEM, sales(), NOW)
    a = r.assess(ResalePolicy())
    assert r.lower == r.value == 100_000_000
    assert a.eligible and a.confidence == 'High'
    assert (a.gross, a.net) == (85_000_000, 82_450_000)
    assert convert(a.net).whole == 4
    assert r.assess(ResalePolicy(90, 0)).net == 90_000_000
    assert r.assess(ResalePolicy(90, 250)).net == 87_750_000
    assert not r.assess(ResalePolicy(yellow_screen=False)).eligible


@pytest.mark.parametrize('pct,fee', [(101, 300), (0, 0), (85, -1), (85, 10001), (85, 0.1)])
def test_invalid_policy(pct, fee):
    with pytest.raises(ValueError):
        ResalePolicy(pct, fee)


def test_bad_configuration_preserves_fair(monkeypatch):
    monkeypatch.setenv('RESALE_FEE_BPS', 'invalid')
    r = estimate(ITEM, sales(), NOW)
    assert r.assess().net is None and r.value and 'invalid resale' in render(r)


def test_independent_activity_and_strength():
    for n, level in [(4, 'Insufficient'), (5, 'Low'), (9, 'Moderate'), (10, 'High')]:
        a = estimate(ITEM, sales(range(1, n+1)), NOW).assess()
        assert a.confidence == level and a.eligible == (n == 10)
    a = estimate(ITEM, sales([10]+list(range(32, 41))), NOW).assess()
    assert a.confidence == 'High' and a.liquidity.label == 'Thin' and a.gross is None
    a = estimate(ITEM, sales(damage=48, bonuses=[dict(title='Warlord', value=16)]), NOW).assess()
    assert a.confidence == 'Low' and a.liquidity.label == 'Active' and not a.eligible


def test_concentrated_weights():
    r = estimate(ITEM, sales([1]*4+[300]*6), NOW)
    assert r.value and r.effective < 5 and r.assess().confidence == 'Low'


def test_quality_proxy_and_stale_history():
    for t, rows in [(dict(ITEM, accuracy=None, quality=50), sales(quality=50)),
                    (ITEM, sales(range(31, 41)))]:
        a = estimate(t, rows, NOW).assess()
        assert a.confidence == 'Low' and a.net is None


def test_repeated_uid_is_not_independent_evidence():
    a = estimate(ITEM, [dict(r, uid=1) for r in sales()], NOW).assess()
    assert not a.eligible and a.liquidity.label == 'Active'
    assert 'insufficient distinct UIDs' in a.reasons


def test_frequency_and_prior_uid_intervals():
    rows = sales([1, 7, 14, 30, 31, 60, 90, 91])
    t = dict(ITEM, uid=201)
    rows[1]['uid'] = 201
    a = estimate(t, rows, NOW).assess()
    assert a.liquidity.counts == (2, 3, 4, 7)
    assert a.liquidity.previous_30 == 2 and a.liquidity.latest_days == 1
    assert a.liquidity.uid_gap_days == 6 and a.liquidity.interval_days == 7
    assert a.liquidity.label == 'Occasional'


@pytest.mark.parametrize('price,trend', [(90,'Falling'), (110,'Rising'), (100,'Steady')])
def test_movement(price, trend):
    rows = sales([1, 2, 3, 4, 5, 31, 32, 33, 34, 35], price=100)
    for r in rows[:5]:
        r['price'] = price
    a = estimate(ITEM, rows, NOW).assess()
    assert a.movement == trend and a.eligible == (price == 100)
    rows[-1]['damage'] += 2
    assert estimate(ITEM, rows, NOW).assess().movement == 'Unknown'


def test_unstable_and_incomplete_windows():
    rows = sales()
    for r in rows[:4]:
        r['price'] *= 3
    assert 'unstable price spread' in estimate(ITEM, rows, NOW).assess().reasons
    assert estimate(ITEM, rows, NOW, policy=Policy(days=30)).assess().liquidity.partial
    capped = estimate(ITEM, sales([1]*501), NOW).assess()
    assert capped.liquidity.partial and capped.liquidity.counts[0] == 500


@pytest.mark.parametrize('rarity,double', [('orange', False), ('red', False), ('yellow', True)])
def test_manual_only(rarity, double):
    bonuses = ITEM['bonuses'] + ([dict(title='Focus', value=2)] if double else [])
    t = dict(ITEM, rarity=rarity, bonuses=bonuses)
    r = estimate(t, sales(rarity=rarity, bonuses=bonuses), NOW)
    assert r.value and not r.assess().eligible
    assert (r.assess().gross is not None) == (rarity == 'orange')


def test_cutoff_and_identity():
    rows = sales()
    for row in [dict(rows[0], ended=NOW), dict(rows[0], ended=NOW+1),
                dict(rows[0], sold=False), dict(rows[0], rarity='orange'),
                dict(rows[0], item_id=99), dict(rows[0], bonuses=[])]:
        a = estimate(ITEM, rows[1:]+[row], NOW).assess()
        assert a.liquidity.counts[2] == 9 and not a.eligible
    assert estimate(ITEM, rows, NOW, exclude=1).assess().gross is None
    assert not estimate(dict(ITEM, bonuses=[]), rows, NOW).assess().eligible


def test_uid_conflict_blocks_screen_and_future_uid_is_ignored():
    t = dict(ITEM, uid=999)
    prior = dict(sales()[0], id=901, item_id=99, uid=999)
    a = estimate(t, sales(), NOW, uid_sales=[prior]).assess()
    assert not a.eligible and 'UID item mismatch' in a.reasons
    assert estimate(t, sales(), NOW, uid_sales=[dict(prior, ended=NOW)]).assess().eligible


@pytest.mark.parametrize('stamp,error', [(None,None), (NOW+1,None), (NOW-DAY,None),
                                         (NOW,'partial'), (NOW,None)])
def test_live_context(stamp, error):
    conn = AsyncMock()
    conn.fetch.return_value = sales()
    t = dict(ITEM, source='market', stamp=stamp, error=error, price=1)
    r = asyncio.run(value_target(conn, t, cutoff=NOW))
    a = r.assess()
    assert a.eligible == bool(a.liquidity.supply) == (stamp == NOW and not error)
    assert r.value == 100_000_000 and conn.fetch.await_count == 1
    text = render(r, True, True)
    assert all(k in text for k in ['Confidence', 'Liquidity', 'trend', 'Future resale screen', 'DP'])
    if a.eligible:
        assert 'net $82,450,000' in text and 'replacement' in text
