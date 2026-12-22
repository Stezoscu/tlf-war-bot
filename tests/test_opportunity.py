import time

import pytest

from commands.opportunities import configure, describe, COMMANDS
from test_auction_database import cluster, isolated
from test_auction_watch import Pool, prepare
from test_live_market import market, refresh
from utils import opportunity_store as store
from utils.opportunity import assess, policy, preset

NOW=int(time.time())
X=dict(source='market',identity=1,stamp=NOW,uid=1,price=100_000_000,name='Delta Gloves',
       item_id=1,rarity='yellow',bonuses=[dict(title='Test',value=10)],armour=45)
EV=dict(net=115_000_000,gross=120_000_000,supported=True,confidence='High',liquidity='Active',
        fair=140_000_000,matches=10)


def test_independent():
    p=preset()
    assert assess(X,EV,p,NOW)['kind']=='both'
    assert assess(X,EV,{},NOW)['kind']=='resale'
    high=dict(X,price=300_000_000)
    assert assess(high,EV,p,NOW)['kind']=='personal'
    configure(p,'owned','Vanguard Gloves','hands',dict(priority=4))
    assert assess(high,EV,p,NOW)['kind']=='ineligible'
    assert assess(dict(high,name='Delta Boots'),EV,p,NOW)['personal']
    p['rules']['delta gloves']['exception']=True
    assert assess(high,EV,p,NOW)['personal']


def test_preferences():
    p={}
    configure(p,'rule',X['name'],'hands',dict(required='test',minimum=11,armour=45))
    assert not assess(X,EV,p,NOW)['personal']
    p['rules']['delta gloves']['minimum']=10
    assert assess(X,EV,p,NOW)['personal']
    assert not assess(dict(X,armour=None),EV,p,NOW)['personal']
    p['rules']['delta gloves']['set_name']='Delta'
    assert not assess(X,EV,p,NOW)['personal']


@pytest.mark.parametrize('key,value',[('profit',1),('roi',14),('exposure',21),('limit',200000001),('cost',-1)])
def test_tighten(key,value):
    with pytest.raises(ValueError):
        policy({key:value})


def test_exact_limits():
    assert assess(X,EV,{},NOW)['ceiling']==100_000_000
    assert not assess(X,EV,{'policy':dict(cost=1)},NOW)['resale']
    assert assess(X,EV,{'policy':dict(available=99,cost=1)},NOW)['ceiling']==98
    assert assess(X,dict(EV,net=40_000_000),{},NOW)['ceiling']==30_000_000
    assert not assess(X,dict(EV,net=114_999_999),{},NOW)['resale']
    assert 'unknown' in describe(assess(X,EV,{},NOW))


@pytest.mark.parametrize('bad',[dict(stamp=NOW+1),dict(error=True),dict(stamp=NOW-7201),
                                 dict(source='auction',ends=NOW),dict(conflict=True)])
def test_stale(bad):
    assert assess(dict(X,**bad),EV,preset(),NOW)['kind']=='ineligible'


@isolated
async def test_persistence(c,another):
    await prepare(c)
    await store.migrate(c)
    await store.migrate(c)
    await store.trading_ledger.migrate(c)
    await refresh(c,market(stamp=int(time.time())))
    await store.edit(c,17,lambda s:configure(s,'rule','Benelli M1 Tactical','primary',{}))
    assert await store.profile(c,18)==({},0)
    pool=Pool(c)
    cache={}
    await store.cycle(pool,cache)
    await store.cycle(pool,cache)
    assert await c.fetchval('SELECT count(*) FROM opportunity')==2
    rows,n=await store.current(c,17,int(time.time()))
    assert n==1 and rows[0]['kind']=='personal'
    assert (await store.current(c,18,int(time.time())))[0][0]['kind']=='ineligible'
    await c.execute("UPDATE market_scan SET error='partial'")
    assert not (await store.current(c,17,int(time.time())))[0]
    assert len(COMMANDS)==3
