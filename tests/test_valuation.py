import csv
import io
import time
from contextlib import asynccontextmanager
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from commands.market import marketcompare
from commands.valuation import export_csv, manual_input, render, valuation
from test_auction_database import cluster, isolated
from test_live_market import UID, init, refresh, market, auctions
from utils.auction_live import Worker
from utils.currency import convert
from utils.valuation import DAY, MAX_ROWS, Policy, estimate, match_tier
from utils.valuation_backtest import database_replay, metrics, replay, synthetic
from utils.valuation_queries import resolve, candidates
from utils.valuation_study import study_metrics, slot, study

NOW = int(time.time())
P = Policy()
TARGET = dict(uid=UID,item_id=23,category='Primary',subtype='Shotgun',rarity='yellow',
              damage=46,accuracy=69,quality=116,armour=None,
              bonuses=[dict(title='Warlord',value=15),dict(title='Focus',value=3)])


def sale(i,price=100,age=1,**attrs):
    return {**TARGET,'id':i,'uid':UID+i,'category':'Weapon','price':price,'bids':2,
            'ended':NOW-age*DAY,'sold':True,**attrs}


def cohort(**attrs):
    return [sale(i,**attrs) for i in range(1,7)]


def test_unordered_bonus_values():
    reversed_pair = list(reversed(TARGET['bonuses']))
    assert match_tier(TARGET,sale(1,bonuses=reversed_pair,quality=200),P)==1
    for bonuses in [reversed_pair[:1],[],[dict(title='Different',value=3),reversed_pair[1]],
                    [dict(title='Focus',value=None),reversed_pair[1]],
                    [dict(title='Focus',value=4),reversed_pair[1]]]:
        assert match_tier(TARGET,sale(1,bonuses=bonuses),P) is None


@pytest.mark.parametrize('attrs',[dict(item_id=12),dict(subtype='Rifle'),dict(category='Armor'),
                                  dict(rarity='orange'),dict(accuracy=None),dict(damage=56)])
def test_reject_incompatible(attrs):
    assert not estimate(TARGET,cohort(**attrs),NOW).value


def test_tiers_stop_on_sufficient_evidence():
    wide = cohort(damage=48)
    near = cohort(bonuses=[dict(title='Warlord',value=14),TARGET['bonuses'][1]])
    assert estimate(TARGET,wide,NOW).tier==2
    assert estimate(TARGET,near,NOW).tier==3
    rows = cohort()+[sale(10,price=10000,accuracy=72)]
    result = estimate(TARGET,rows,NOW)
    assert result.tier==1 and len(result.matches)==6 and result.value==100


def test_missing_and_quality_fallback():
    partial = dict(TARGET,accuracy=None)
    assert estimate(partial,cohort(quality=125),NOW).tier==2
    for attrs in [dict(quality=None),dict(rarity=None),dict(bonuses=[])]:
        assert estimate(dict(partial,**attrs),cohort(),NOW).value is None
    armour = dict(TARGET,category='Armour',armour=47,damage=None,accuracy=None)
    assert estimate(armour,cohort(category='Armor',armour=47.5),NOW).value==100


def test_recency_outlier_and_effective_size():
    rows = [sale(i,100,1) for i in range(1,5)]+[sale(i,500,280) for i in range(5,10)]+[sale(10,10**10)]
    result = estimate(TARGET,rows,NOW)
    assert result.value==100 and result.baseline==500
    # The recent outlier carries over 10% of the weight, so P90 must include it.
    assert result.upper==10**10 and 'Wide price spread.' in result.notes
    assert 3<result.effective<10 and result.recent==5
    assert result.distribution[1]==500 and result.lower<=result.value<=result.upper
    assert result.matches[0]['weight']>result.matches[-1]['weight']


def test_validity_uid_and_temporal_exclusion():
    same = sale(7,uid=UID)
    bad = [sale(8,ended=1),sale(9,sold=False),sale(10,bids=0),sale(11,price=0),
           sale(12,age=0),sale(13,age=-1),sale(14)]
    result = estimate(TARGET,[same,same,*bad],NOW,exclude=14,uid_sales=[same])
    assert len(result.uid_sales)==len(result.matches)==1 and not result.value
    assert estimate(TARGET,cohort(seen=NOW),NOW,known=True).value is None
    assert estimate(TARGET,cohort(seen=NOW-1),NOW,known=True).value==100


def test_replay_metrics_and_leakage():
    rows = [sale(i,price=100,age=20-i) for i in range(1,6)]
    rows.extend([sale(6,price=200,age=1),sale(7,price=9999,age=-1)])
    stats = replay(rows,NOW)
    assert stats['model']['eligible']==6 and stats['model']['valued']==1
    assert stats['model']['median_ape']==50 and stats['model']['median_signed_pct']==-50
    assert stats['model']['mean_ape']==50 and stats['model']['range_coverage_pct']==0
    assert stats==replay(list(reversed(rows)),NOW)
    assert metrics([])['coverage_pct'] is None
    assert replay(synthetic(),NOW)['groups']['rarity/red']['model']['valued']==0


def test_money(monkeypatch):
    monkeypatch.setenv('VALUATION_DP_DOLLARS','23500000')
    monkeypatch.setenv('VALUATION_GBP_PER_25','77.17')
    x = convert(23500000*25,now=42)
    assert x.whole==x.packs==25 and x.gbp==x.whole_gbp==Decimal('77.17') and x.calculated_at==42
    assert convert(0).whole==0 and convert(23500001).whole==2
    assert convert(1).whole_gbp==Decimal('3.0868')
    monkeypatch.setenv('VALUATION_DP_DOLLARS','10')
    assert convert(11).packs==Decimal('1.1')
    monkeypatch.setenv('VALUATION_GBP_PER_25','NaN')
    with pytest.raises(ValueError):
        convert(1)


def test_settings_and_manual_validation(monkeypatch):
    monkeypatch.delenv('VALUATION_HALF_LIFE', raising=False)
    assert Policy.configured().half_life==30
    monkeypatch.setenv('VALUATION_MINIMUM','10')
    assert Policy.configured().minimum==10
    monkeypatch.setenv('VALUATION_DAYS','-1')
    with pytest.raises(ValueError):
        Policy.configured()
    with pytest.raises(ValueError):
        manual_input('yellow','Warlord',15,'Focus',None,46,69,None,116)


def test_study_thresholds_and_slot():
    assert slot(dict(name='Type 98 Anti Tank',category='Weapon',subtype='Heavy artillery'))=='secondary'
    assert slot(dict(name='Benelli M1 Tactical',category='Weapon',subtype='Shotgun'))=='primary'
    results = []
    for value in [75,85,100,115,125,130]:
        results.append((sale(1),estimate(TARGET,cohort(price=value),NOW)))
    m = study_metrics(results)
    assert m['over25']==16.67 and m['under25']==0
    assert m['over15']==33.33 and m['under15']==16.67
    assert m['within30']==100 and m['within20']==50
    assert m['below_lower']==50
    assert 'Weak evidence' in render(results[0][1])


def test_export_limit_and_formula_escape():
    attr = dict(bonuses=[dict(title='=formula',value=2)])
    result = estimate(dict(TARGET,**attr),[sale(i,**attr) for i in range(1,550)],NOW)
    rows = list(csv.DictReader(io.StringIO(export_csv(result).decode('utf-8-sig'))))
    assert len(result.matches)==MAX_ROWS and len(rows)==100 and rows[0]['bonuses'].startswith("'=")
    assert 'P10' in render(result,True,True) and 'no cash-out' in render(result,True,True)


async def prepare(c):
    await init(c)
    await c.execute("""
        INSERT INTO auction_facts(id,ended,item_id,name,category,subtype,uid,rarity,
            price,bids,damage,accuracy,quality,sold)
        SELECT i,$1::bigint-i*100,23,'Benelli','Weapon','Shotgun',$2::bigint+i,'yellow',
            300,3,46,69,116,true FROM generate_series(1,600) i;
    """,NOW,UID)
    await c.execute("""
        INSERT INTO auction_bonus SELECT id,1,'Focus',3 FROM auction_facts;
        INSERT INTO auction_bonus SELECT id,2,'Warlord',15 FROM auction_facts;
    """)
    await refresh(c,market())
    active = auctions(ids=(999,))
    active['auctionhouse'][0]['item']['uid'] = UID+1
    await refresh(c,active,source='auction')


@isolated
async def test_sql_limits_and_sources(c,another):
    await prepare(c)
    start = time.perf_counter()
    rows = await candidates(c,TARGET,NOW,P)
    assert len(rows)==MAX_ROWS+1
    for source,key in [('market',UID),('auction',999),('uid',UID),('historical',10),('manual',23)]:
        result = await resolve(c,source,str(key),TARGET)
        assert result.value==300 and len(result.matches)==500
        if source=='historical':
            assert all(r['id']>10 for r in result.matches)
        if source=='market':
            assert result.difference==200
        if source=='auction':
            assert result.difference==-200 and result.uid_sales[0]['id']==1
    await refresh(c,auctions(ids=(999,)),source='auction')
    with pytest.raises(ValueError,match='Multiple live'):
        await resolve(c,'uid',str(UID))
    print('Five source valuations plus candidate read (ms)',round(1000*(time.perf_counter()-start),1))
    assert await c.fetchval('SELECT max(version) FROM market_schema_version')==5


@isolated
async def test_database_backtest(c,another):
    await prepare(c)
    with pytest.raises(RuntimeError,match='Read-only'):
        await study(c,'holdout')
    async with c.transaction(readonly=True):
        sample = await c.fetch('SELECT * FROM auction_facts WHERE id=1')
        measured = await study(c,'holdout',[dict(sample[0],bonuses=TARGET['bonuses'])])
        assert measured['model']['valued']==1 and measured['recent']['valued']==1
    await c.execute("""INSERT INTO auction_raw(id,payload,collected_at)
        SELECT id,'{}',to_timestamp(ended+1) FROM auction_facts WHERE id<=20""")
    await c.execute("UPDATE auction_raw SET collected_at=now() WHERE id>=7")
    result = await database_replay(c,NOW,limit=5)
    assert result['model']['eligible']==5 and result['model']['valued']==1
    assert result['model']['mean_ape']==0
    assert (await database_replay(c,NOW,limit=5,known=False))['model']['valued']==5
    with pytest.raises(ValueError):
        await database_replay(c,NOW,limit=121)


@isolated
async def test_private_discord(c,another):
    await prepare(c)
    class Pool:
        @asynccontextmanager
        async def acquire(self,**kwargs):
            yield c
    for command in [valuation,marketcompare]:
        interaction = SimpleNamespace(client=SimpleNamespace(pool=Pool(),live=Worker()),
                                      response=AsyncMock(),followup=AsyncMock())
        opts = dict(source='market',identifier=str(UID),currency=True,detailed=True)
        if command is valuation:
            opts.update(export=True)
        await command.callback(interaction,**opts)
        sent = interaction.followup.send.await_args
        assert sent.kwargs['ephemeral'] and len(sent.args[0])<=2000
        assert 'Estimated value **$300**' in sent.args[0] and 'DP' in sent.args[0]
        assert 'Liquidity' in sent.args[0] and 'Future resale screen' in sent.args[0]
        if command is valuation:
            assert sent.kwargs['files'][0].filename=='valuation-comparables.csv'
        else:
            assert 'median' in sent.args[0]
