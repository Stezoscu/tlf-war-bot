"""Synthetic contract examples only. No live connections or provider exports."""
import asyncio
from functools import wraps
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import pytest

from utils import bazaar, tornw3b as api
from utils.dashboard_views import report as dashboard
from commands.market import marketstatus

def run(fn):
    @wraps(fn)
    def test(*args,**kwargs):
        return asyncio.run(fn(*args,**kwargs))
    return test


NOW = 1797900000
NAME = 'Example Rifle'


def ranked(**changes):
    row = dict(uid='000123',itemId=23,itemName=NAME,weaponType='primary',rarity='Yellow',
               quantity=1,price=90_000_000,damage='46.1',accuracy='69',quality=None,
               bonuses={'1':dict(bonus='Warlord',value=15)},playerName='PRIVATE',
               source='bazaar',lastUpdated=datetime.fromtimestamp(NOW-10,timezone.utc).isoformat())
    return dict(total_count=1,weapons=[dict(row,**changes)])


def book(**changes):
    row = dict(uid='123',item_id=23,id=987,quantity=1,price=90_000_000,
               last_checked=NOW-8,content_updated=NOW-300)
    return dict(item_id=23,item_name=NAME,page=1,total_count=1,has_more=False,
                generated_at=NOW-20,listings=[dict(row,**changes)])


def fixture(*pages):
    return api.Client(AsyncMock(side_effect=[(200,None,p) for p in pages]),api.Budget())


async def refresh(cache, page, now=NOW):
    await cache.refresh(fixture(page),23,NAME,'weapons' in page,lambda:now)


@run
async def test_disabled():
    with patch.object(api.aiohttp,'ClientSession') as session:
        for ranked_route in (True,False):
            with pytest.raises(PermissionError):
                await api.Client().page(23,NAME,ranked_route)
        with pytest.raises(PermissionError):
            await api.anonymous(api.BASE+'/ranked-weapons',{})
        session.assert_not_called()
    assert not api.SHARED.calls
    status, = await bazaar.report(None,1,NOW)
    assert 'disabled' in status and 'awaiting permission' in status
    from utils.dashboard_views import page
    with patch.object(bazaar.db,'observations',AsyncMock(return_value={})):
        body = await page(None,1,'test',{'view':'Market'})
        assert status in body and 'No observations match' in body


@run
async def test_routes_and_limits():
    t = [0]
    budget = api.Budget(2,lambda:t[0])
    client = api.Client(AsyncMock(side_effect=[(200,None,{}),(200,None,{}),(429,'120',None)]),budget)
    await client.page(23,NAME,True,1)
    client.transport.assert_called_with(api.BASE+'/ranked-weapons',dict(weaponName=NAME,offset=100,limit=100))
    await client.page(23,NAME,False)
    client.transport.assert_called_with(api.BASE+'/marketplace/23',dict(page=1,limit=100))
    with pytest.raises(api.Limited):
        await client.page(23,NAME,True)
    t[0]=60
    with pytest.raises(api.Limited):
        await client.page(23,NAME,True)
    t[0]=179
    with pytest.raises(api.Limited):
        budget.take()
    t[0]=180
    budget.take()
    with pytest.raises(ValueError):
        api.Budget(6)


@run
@pytest.mark.parametrize('changes',[dict(uid=None),dict(uid='-1'),dict(quantity=True),
    dict(price=0),dict(quality='nan'),dict(lastUpdated='2026-12-22'),dict(itemId=42)])
async def test_invalid(changes):
    with pytest.raises(ValueError):
        await refresh(bazaar.Cache(),ranked(**changes))


@run
async def test_partial_mixed_and_changed_totals():
    cache = bazaar.Cache()
    await refresh(cache,ranked())
    p = book()
    p.update(total_count=101,has_more=True,listings=[book(uid=str(i))['listings'][0] for i in range(1,101)])
    for changes in (dict(generated_at=NOW),dict(total_count=100),dict(page=3)):
        q = dict(book(),total_count=101,page=2)
        q.update(changes)
        with pytest.raises(ValueError):
            await cache.refresh(fixture(p,q),23,NAME,False,lambda:NOW)
        assert cache.books[23,True] and not list(cache.unique([],NOW))
    await cache.refresh(fixture(p,dict(book(),total_count=101,page=2)),23,NAME,False,lambda:NOW)
    assert len(list(cache.unique([],NOW)))==101


@run
async def test_uid_merge_conflict_and_official_precedence():
    cache = bazaar.Cache()
    for source in ('auction','item_market'):
        await refresh(cache,ranked(source=source))
        assert not list(cache.unique([],NOW))
    await refresh(cache,book())
    await refresh(cache,ranked())
    x, = cache.unique([],NOW)
    assert x['uid']==123 and x['damage']==46.1 and x['routes']==['book','ranked']
    assert x['stamp']==NOW-20 and 'PRIVATE' not in str(cache.books)
    assert not list(cache.unique([dict(uid=123,source='auction')],NOW))
    assert not list(cache.unique([dict(uid=123,source='market')],NOW))
    await refresh(cache,dict(book(price=123),generated_at=NOW-12))
    assert not list(cache.unique([],NOW))


@run
@pytest.mark.parametrize('ttl',[0,300])
async def test_retention_and_replay(ttl):
    cache = bazaar.Cache(ttl)
    await refresh(cache,book())
    await refresh(cache,dict(book(price=100),generated_at=NOW-12))
    assert len(cache.history)==bool(ttl)
    with pytest.raises(ValueError):
        await refresh(cache,book())
    assert not list(cache.unique([],NOW+301)) and not cache.history and not cache.books


@run
async def test_private_reporting_real_estimator(monkeypatch):
    cache = bazaar.Cache()
    await refresh(cache,ranked())
    monkeypatch.setattr(bazaar,'preview',cache)
    monkeypatch.setattr(bazaar.db,'profile',AsyncMock(return_value=({},0)))
    monkeypatch.setattr(bazaar.db,'apply_balance',AsyncMock())
    monkeypatch.setattr(bazaar.db,'observations',AsyncMock(return_value={}))
    x, = cache.unique([],NOW)
    sales = [dict(x,id=i,price=120_000_000,sold=True,bids=2,ended=NOW-i*86400,uid=i)
             for i in range(1,16)]
    conn = AsyncMock()
    conn.fetch.side_effect = [sales,[],sales,[]]
    lines = await dashboard(conn,1,'Market',{},NOW)
    assert 'TornW3B' in lines[0] and 'estimate $120,000,000' in lines[1] and 'simulated' in lines[1]
    async def respond(interaction, render):
        assert 'TornW3B Example Rifle' in await render(conn)
    with patch('commands.market.respond',respond),patch('commands.market.time.time',return_value=NOW), \
         patch('commands.market.INTERVAL',{}),patch('commands.market.warning',return_value='ok'), \
         patch('commands.market.watch_lines',AsyncMock(return_value=[])), \
         patch('commands.market.snapshot',AsyncMock(return_value=(
             dict(complete=True,processed=1,total=1,updated_at=None),
             [dict(stream='primary',last_completed_at=None)]))):
        await marketstatus.callback(AsyncMock())
    assert conn.fetch.await_count==4
    conn.execute.assert_not_called()
    await refresh(cache,book(uid='345'))
    assert 'insufficient attributes' in (await bazaar.report(conn,1,NOW,{},lambda y:y['uid']==345))[1]
