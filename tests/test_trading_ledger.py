from types import SimpleNamespace
from unittest.mock import AsyncMock
import csv
import io

import pytest
from commands.ledger import ledger_command, summary
from test_auction_database import cluster,isolated
from test_auction_watch import Pool, prepare, gear
from utils import trading_ledger as ledger, opportunity_store as db, auction_watch as watch

NOW=1797895837
BUY=dict(uid=123,name='Axe',price=80_000_000,costs=1_000_000,category='melee',
         source='auction',purpose='resale',notes='=1+1',at=NOW-86400)
SALE=dict(price=100_000_000,fees=3_000_000,costs=1_000_000,source='market',at=NOW)


async def setup(c):
    await prepare(c)
    await db.migrate(c)
    await db.alerts.migrate(c)
    await ledger.migrate(c)
    await ledger.migrate(c)
    assert await c.fetchval('SELECT max(version) FROM market_schema_version')==9


def test_costs():
    r=dict(buy=BUY,sale=SALE)
    t=ledger.totals(r,NOW)
    assert t['held_days']==1 and t['cost']==81_000_000 and t['net']==96_000_000
    assert t['realised']==15_000_000
    assert ledger.totals(dict(buy=BUY),NOW)['realised'] is None
    assert ledger.timestamp('2026-01-01',NOW)==1767225600


@pytest.mark.parametrize('date',['not a date','2040-01-01','1969-12-15'])
def test_bad_date(date):
    with pytest.raises(ValueError):
        ledger.timestamp(date,NOW)


@isolated
async def test_private_transactions(c,another):
    await setup(c)
    key=await ledger.change(c,1,'buy',None,BUY,NOW)
    assert not await ledger.positions(c,2)
    with pytest.raises(ValueError):
        await ledger.change(c,2,'sell',key,SALE,NOW,True)
    with pytest.raises(ValueError):
        await ledger.change(c,1,'buy',None,BUY,NOW)
    with pytest.raises(ValueError):
        await ledger.change(c,1,'sell',key,SALE,NOW)
    with pytest.raises(ValueError):
        await ledger.change(c,1,'listing',key,dict(source='market',price=3,at=1),NOW)
    for price in [101_000_000,102_000_000]:
        await ledger.change(c,1,'listing',key,dict(source='market',price=price),NOW)
    await ledger.change(c,1,'sell',key,SALE,NOW,True)
    with pytest.raises(ValueError):
        await ledger.change(c,1,'sell',key,SALE,NOW,True)
    await ledger.change(c,1,'correct_sale',key,dict(fees=5_000_000),NOW,True)
    rows=await ledger.positions(c,1)
    assert ledger.totals(rows[0],NOW)['realised']==13_000_000
    assert len(rows[0]['listings'])==2
    assert await c.fetchval('SELECT count(*) FROM trade_revision')==5
    data=list(csv.DictReader(io.StringIO(ledger.export(rows,NOW).decode('utf-8-sig'))))
    assert data[0]['notes']=="'=1+1" and data[0]['sale_dollars_per_dp']=='23500000'
    assert '13.00%' in summary(await ledger.balance(c,1,10**9,NOW),True,100_000_000)
    await ledger.change(c,1,'reopen',key,{},NOW,True)
    assert (await ledger.balance(c,1,10**9,NOW))['realised']==0
    await ledger.change(c,1,'void',key,{},NOW,True)
    assert (await ledger.balance(c,1,10**9,NOW))['stock']==0


@isolated
async def test_capital(c,another):
    await setup(c)
    await watch.save(c,1,2,NOW,add=True,data=gear(2),bid=True,committed=50_000_000)
    assert (await db.profile(c,1))[1]==1
    await ledger.change(c,1,'buy',None,dict(BUY,uid=gear(2)['uid'],watch=2),NOW)
    await ledger.change(c,1,'buy',None,dict(BUY,purpose='personal'),NOW)
    t=await ledger.balance(c,1,10**9,NOW)
    assert t['personal']==t['stock']==81_000_000
    assert t['committed']==0 and t['available']==919_000_000
    assert t['turnover']==.081 and t['opened']['melee']==81_000_000
    s={}
    await db.apply_balance(c,1,s)
    assert s['policy']['available']==919_000_000
    await watch.save(c,1,3,NOW,add=True,data=dict(gear(3),uid=444),bid=True)
    await db.apply_balance(c,1,s)
    assert s['policy']['available']==0


@isolated
async def test_discord(c,another):
    await setup(c)
    i=SimpleNamespace(user=SimpleNamespace(id=17),client=SimpleNamespace(pool=Pool(c)),
                      response=AsyncMock(),followup=AsyncMock())
    await ledger_command.callback(i,'buy',uid='888',price=300,name='Example',category='armour',
                                  purpose='personal',source='other')
    assert 'recorded' in i.followup.send.await_args.args[0]
    await ledger_command.callback(i,'export')
    assert i.followup.send.await_args.kwargs['ephemeral']
    assert i.followup.send.await_args.kwargs['files'][0].filename=='ledger.csv'
    i.user.id=18
    await ledger_command.callback(i,'inventory')
    assert 'Example' not in i.followup.send.await_args.args[0]


@isolated
async def test_portfolio_mark(c,another):
    from utils.portfolio import inventory
    from unittest.mock import patch
    await setup(c)
    key=await ledger.change(c,1,'buy',None,BUY,NOW)
    await db.edit(c,1,lambda s:s.update(owned={'axe':dict(uid=123,equipped=True)}))
    assert 'Insufficient' in str(await inventory(c,1,NOW))
    assert 'Axe' not in str(await inventory(c,2,NOW))
    with pytest.raises(ValueError):
        await ledger.change(c,2,'mark',key,dict(uid=123,fair=123),NOW)
    ev=dict(fair=70000000,net=None,liquidity='Thin',confidence='Low')
    with patch('utils.portfolio.mark',AsyncMock(return_value=ev)):
        report=str(await inventory(c,1,NOW,save=True))
        assert 'equipped' in report and '-11,000,000' in report
        ev['fair']-=100
        assert '-100 vs saved' in str(await inventory(c,1,NOW))
    await ledger.change(c,1,'correct_buy',key,dict(uid=456),NOW)
    assert 'mark' not in (await ledger.positions(c,1))[0]


def test_watch_limits():
    from utils.portfolio import exposure
    w=dict(auction=7,maximum=400,committed=None,bid=False,purpose='resale',
           ends=NOW+1,data=dict(uid=321),complete=False)
    t=exposure([dict(buy=BUY)],[w,dict(w,auction=8,data=dict(uid=123),bid=True,committed=200)],
               1000000000,NOW)
    assert t['uncommitted']==1 and t['potential']==400
    assert t['committed']==0 and t['available']==919000000


def test_actual_performance():
    from utils.planning import results,allocate
    profit,lines=results([dict(buy=dict(BUY,expected_profit=99),sale=SALE),
                         dict(buy=dict(BUY,purpose='personal'),sale=SALE),
                         dict(buy=BUY,sale=SALE,void=True),dict(buy=BUY)],NOW,10**9)
    assert profit==15000000 and 'purchases 2' in str(lines)
    assert '4,000,000' in str(lines) and 'expected $99' in str(lines)
    with pytest.raises(ValueError):
        allocate({},101)


@isolated
async def test_goals(c,another):
    from utils.planning import plan,allocate
    from utils.opportunity import preset
    await setup(c)
    def configure(s):
        s.update(preset())
        assert not s['owned']
        s['owned']['dune gloves']=dict(name='Dune Gloves',slot='hands',priority=1,equipped=True)
        s['rules']['vanguard gloves']['target']=20000000
        allocate(s,50)
    await db.edit(c,1,configure)
    key=await ledger.change(c,1,'buy',None,BUY,NOW)
    assert 'gap T$20,000,000' in str(await plan(c,1,NOW,'hands'))
    await ledger.change(c,1,'sell',key,SALE,NOW,True)
    goals=str(await plan(c,1,NOW,'hands'))
    assert 'gap T$12,500,000' in goals and '1 whole' in goals
    assert 'Dune Gloves' in goals and 'Riot Helmet' not in goals
    assert 'Dune Gloves' not in str(await plan(c,2,NOW))
