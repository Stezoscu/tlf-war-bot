import asyncio
import time
from unittest.mock import AsyncMock, MagicMock

import pytest
from test_auction_database import cluster, isolated
from test_auction_watch import prepare, Pool
from test_live_market import market, refresh, collect, ROOT
from test_opportunity import X, EV, NOW
from utils import opportunity_store as db, market_source as src


def test_fair_under_continuous_arrivals():
    items={i:dict(X,identity=i) for i in range(510)}
    cache,waiting={},{}
    for i in range(33):
        batch=db.batch(items,cache,waiting,NOW)
        assert len(batch)<=64
        for k in batch:
            cache[k]=(items[k],NOW,dict(EV,valued_at=NOW))
            waiting.pop(k)
        items={**{k:dict(X,identity=k) for k in range(-40*i-40,-40*i)},**items}
    assert all(k in cache for k in range(510))


def test_change_before_refresh():
    items={i:X for i in range(100)}
    cache={i:(X,NOW-900,dict(EV,valued_at=NOW-900)) for i in items}
    items[99]=dict(X,price=1)
    assert 99 in db.batch(items,cache,{},NOW)


def test_reuse_expires_and_rejects_changes():
    old=X,NOW,dict(EV,valued_at=NOW)
    x=dict(X,stamp=NOW+1)
    assert db.reusable(old,x,NOW+1)
    assert not db.reusable(old,x,NOW+900)
    for change in [dict(price=99),dict(error=True),dict(conflict=True),dict(armour=30)]:
        assert not db.reusable(old,dict(x,**change),NOW+2)


def test_pagination_reasons():
    assert asyncio.run(collect(market(total=352))).error=='terminal total mismatch'
    first=market(total=2,link=ROOT+'itemmarket?offset=1')
    result=asyncio.run(collect(first,market(total=2,stamp=first['itemmarket']['cache_timestamp']-1,uid=2)))
    assert result.error=='mixed publications' and result.pages==1


def test_expired_legacy_heads(monkeypatch):
    monkeypatch.setattr(src,'get_api_key',lambda purpose:'fixture')
    monkeypatch.setattr(src,'_heads',src.OrderedDict())
    monkeypatch.setattr(src,'get_json',AsyncMock(return_value=market(stamp=NOW-4000)))
    before=src.client.repeats
    async def run():
        await src.fetch_page('market',23)
        await src.fetch_page('market',23)
        src._heads[23]=(0,src._heads[23][1])
        await src.fetch_page('market',23)
    asyncio.run(run())
    assert src.get_json.await_count==2 and src.client.repeats==before+1


@isolated
async def test_large_restart(c,another):
    await prepare(c)
    await db.migrate(c)
    await db.alerts.migrate(c)
    await refresh(c,market(stamp=int(time.time())))
    await c.execute("""
        INSERT INTO market_listing(item_id,source,identity,data,observed,stamp)
        SELECT item_id,source,i,data || jsonb_build_object('uid',i,'id',i),true,stamp
        FROM market_listing CROSS JOIN generate_series(1,510) AS i
    """)
    cache,waiting={},{}
    pool=Pool(c)
    with pytest.MonkeyPatch.context() as m:
        evaluate=AsyncMock(return_value=EV)
        m.setattr(db,'evaluate',evaluate)
        m.setattr(db.asyncio,'sleep',AsyncMock())
        assert await db.cycle(pool,cache,waiting)
        assert evaluate.await_count==64
        cache,waiting={},{}
        for i in range(10):
            if not await db.cycle(pool,cache,waiting):
                break
        assert not waiting and evaluate.await_count==511
        rows,n=await db.current(c,0,int(time.time()))
        assert len(rows)==n==511
        await db.monitor(pool,AsyncMock())
        assert await c.fetchval("SELECT count(*) FROM opportunity_alert")==511
        await c.execute("""INSERT INTO market_listing(item_id,source,identity,data,observed,stamp)
            SELECT item_id,source,i,data,true,stamp FROM
            (SELECT * FROM market_listing LIMIT 1) l CROSS JOIN generate_series(1000,2000) AS i""")
        with pytest.raises(ValueError):
            await db.observations(c)


def test_filtered_budget_and_continuation():
    from utils.live_market import filtered_pause,worker_pause
    client=MagicMock(calls=[time.monotonic()]*12)
    assert filtered_pause(client)==4
    client.calls.extend([time.monotonic()]*15)
    assert filtered_pause(client)==16 and worker_pause({'source':'auction'},client)==25
    fetch=AsyncMock(return_value=market(total=1,link=ROOT+'itemmarket?bonus=Any&offset=1'))
    result=asyncio.run(src.scan('market',23,'Any',fetch,0,local_bonus='Warlord'))
    assert result.error=='inconsistent continuation' and fetch.await_count==1


@isolated
async def test_exact_population_bound(c,another):
    await prepare(c)
    await db.migrate(c)
    await db.alerts.migrate(c)
    await refresh(c,market(stamp=int(time.time())))
    await c.execute("""
        INSERT INTO market_listing(item_id,source,identity,data,observed,stamp)
        SELECT item_id,source,i,data || jsonb_build_object('uid',i,'id',i),true,stamp
        FROM market_listing CROSS JOIN generate_series(1,1499) AS i
    """)
    items=await db.observations(c)
    assert len(items)==1500
    cache,waiting={},{}
    for _ in range(24):
        for k in db.batch(items,cache,waiting,NOW):
            cache[k]=(items[k],NOW,dict(EV,valued_at=NOW))
            waiting.pop(k)
    assert len(cache)==1500 and not waiting
    await c.execute("""INSERT INTO market_listing(item_id,source,identity,data,observed,stamp)
        SELECT item_id,source,9999,data,true,stamp FROM market_listing LIMIT 1""")
    with pytest.raises(ValueError):
        await db.observations(c)


@isolated
async def test_overdue_headroom(c,another):
    from utils.live_market import claim,worker_pause
    await prepare(c)
    await c.execute("UPDATE market_scan SET due=now()-interval '2 minutes' WHERE source='auction'")
    job=await claim(c)
    assert job['overdue'] and job['source']=='auction'
    now=time.monotonic()
    client=MagicMock(calls=[now]*14,started=now)
    assert worker_pause(job,client)==10
    client.started-=61
    assert worker_pause(job,client)==4
    client.calls.append(now)
    assert worker_pause(job,client)==10
    client.calls.extend([now]*10)
    assert worker_pause(job,client)==25
    assert not (await claim(c))['overdue']
