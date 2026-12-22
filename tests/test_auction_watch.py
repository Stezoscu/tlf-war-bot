import asyncio
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from commands import auction_watch as cmd
from test_auction_database import cluster, isolated
from test_live_market import NOW, auctions, init, refresh
from utils import auction_watch as store
from utils.market_source import equipment
from utils.valuation import estimate


def gear(aid=1, remaining=1200, bids=1):
    entry = auctions([aid], bids=bids)['auctionhouse'][0]
    entry['timestamp'] = NOW + remaining
    return equipment('auction', 23, entry, None)


class Pool:
    def __init__(self, conn):
        self.conn = conn

    @asynccontextmanager
    async def acquire(self, **kwargs):
        yield self.conn


async def prepare(conn):
    await init(conn)
    await store.migrate(conn)


@pytest.mark.parametrize('bad', ['0','-1','9.5','https://example.org/1',
                                  'https://api.torn.com/v2/market/1/auctionhouselisting?key=bad'])
def test_identifiers(bad):
    with pytest.raises(ValueError):
        store.identifier(bad)
    assert store.identifier('1') == store.identifier(store.BASE+'1/auctionhouselisting') == 1


def test_targeted_public_fields(monkeypatch):
    entry = dict(auctions()['auctionhouse'][0], buyer={'id':999}, seller={'id':888})
    get = AsyncMock(return_value={'auctionhouselisting':entry})
    monkeypatch.setattr(store,'get_json',get)
    monkeypatch.setenv('TORN_API_KEY_AUCTIONS','fixture')
    assert asyncio.run(store.lookup(1)) == gear(remaining=300)
    assert get.await_args.args[0] == store.BASE+'1/auctionhouselisting?key=fixture'
    assert asyncio.run(store.lookup(2)) is None
    get.side_effect = store.TornError()
    assert asyncio.run(store.lookup(1)) is None


@pytest.mark.parametrize('args', [dict(maximum=-1),dict(notes='a'*301),dict(ceiling=True),
                                  dict(purpose='other'),dict(committed=1)])
def test_preferences(args):
    with pytest.raises(ValueError):
        store.options(None,args)


def test_ceilings():
    assert cmd.ceiling(9_000_000) == 0
    assert cmd.ceiling(50_000_000) == 40_000_000
    assert cmd.ceiling(115_000_000) == 100_000_000
    assert cmd.ceiling(400_000_000) == 200_000_000
    item = dict(gear(), bonuses=[dict(title='Warlord',value=15)])
    sales = [dict(item,id=i,uid=i,price=100_000_000,sold=True,ended=NOW-i) for i in range(1,12)]
    text = cmd.pricing(estimate(item,sales,NOW),50_000_000)
    assert 'net $82,450,000' in text and '64.9%' in text and 'ceiling' in text
    assert 'ceiling' not in cmd.pricing(estimate(item,sales[:4],NOW),50)


@isolated
async def test_private_crud_and_funding(c, another):
    await prepare(c)
    await store.migrate(c)
    assert await c.fetchval('SELECT max(version) FROM market_schema_version') == 6
    await store.save(c,10,1,NOW,add=True,data=gear(),maximum=250_000_000,
                     purpose='personal',notes='private',bid=True,committed=50_000_000)
    assert not await store.watches(c,11)
    for op in [store.save(c,11,1,NOW,maximum=1), store.remove(c,11,1)]:
        with pytest.raises(ValueError):
            await op
    await store.save(c,11,1,NOW,add=True,data=gear(),maximum=1)
    await store.save(c,10,2,NOW,add=True,data=gear(2,600),purpose='both',maximum=50_000_000)
    rows = await store.watches(c,10)
    assert [r['auction'] for r in rows] == [2,1]
    assert rows[1]['notes'] == 'private' and 'manual exception' in cmd.line(rows[1],NOW)
    text = cmd.summary(rows,NOW,True)
    assert '$300,000,000' in text and '$250,000,000' in text and 'DP' in text and '£' in text
    await store.save(c,10,1,NOW,maximum=70,purpose='resale',bid=False,notes='-')
    edited = (await store.watches(c,10))[1]
    assert edited['maximum']==70 and edited['purpose']=='resale' and not edited['committed']
    assert not edited['notes'] and (await store.watches(c,11))[0]['maximum']==1
    await store.remove(c,10,1)
    assert len(await store.watches(c,11))==1
    assert await c.fetchval('SELECT count(*) FROM market_watch')==1


@isolated
async def test_restart_duplicate_extension_and_completion(c, another):
    await prepare(c)
    await store.save(c,10,1,NOW,add=True,data=gear(),five=True,ceiling=True,maximum=150)
    assert not await store.claim(c,NOW)
    other = await another()
    try:
        a,b = await asyncio.gather(store.claim(c,NOW+300),store.claim(other,NOW+300))
        assert len(a+b)==1
        w,reasons,token = (a+b)[0]
        assert reasons == ['15 min']
        assert not await store.claim(other,NOW+400)
        assert (await store.watches(c,10))[0]['pending']==token
        await store.finish(c,w,token,True,NOW+401)
        assert await store.observe(c,w,gear(1,1201,2),NOW+402,NOW+402)
        assert (await store.claim(c,NOW+402))[0][1]==['observed bid above maximum']
        assert not await store.claim(c,NOW+500)
        w = (await store.watches(c,10))[0]
        assert not await store.observe(c,w,gear(),NOW,NOW+502)
        assert await store.observe(c,w,gear(1,2400,3),NOW+503,NOW+503)
        assert not await store.claim(c,NOW+503)
        assert (await store.claim(c,NOW+1500))[0][1]==['15 min']
        assert (await store.claim(c,NOW+2100))[0][1]==['5 min']
        await c.execute("INSERT INTO auction_raw(id,payload) VALUES(1,'{}')")
        assert not await store.claim(c,NOW+2160)
        assert (await store.watches(c,10))[0]['complete']
        assert not await c.fetchval('SELECT due FROM personal_auction')
    finally:
        await other.close()


@isolated
async def test_late_add_and_downtime(c, another):
    await prepare(c)
    await store.save(c,10,1,NOW,add=True,data=gear(1,120),five=True)
    assert (await store.claim(c,NOW))[0][1]==['15 min','5 min']
    await store.save(c,10,2,NOW,add=True,data=gear(2,1200))
    assert (await store.claim(c,NOW+1150))[0][1]==['15 min']
    assert not await store.claim(c,NOW+1300)
    assert cmd.status((await store.watches(c,10))[0],NOW+1300).startswith('elapsed')


@isolated
async def test_shared_and_missing(c,another):
    await prepare(c)
    await refresh(c,auctions(),source='auction')
    data,stamp = await store.shared(c,1)
    assert data['id']==1 and stamp==NOW
    await store.save(c,10,2,NOW,add=True,data=gear(2,2600),stamp=NOW-2000)
    with pytest.MonkeyPatch.context() as m:
        lookup = AsyncMock(return_value=None)
        m.setattr(store,'lookup',lookup)
        await store.refresh_one(Pool(c),NOW+900)
        lookup.assert_awaited_once()
    w = (await store.watches(c,10))[0]
    assert w['missing'] and 'stale' in cmd.line(w,NOW+1000)
    assert not w['complete'] and (await store.claim(c,NOW+1700))[0][1]==['15 min']


@isolated
async def test_private_command_and_dm_failure(c,another):
    await prepare(c)
    user = SimpleNamespace(id=22,send=AsyncMock(side_effect=RuntimeError('closed')))
    bot = SimpleNamespace(pool=Pool(c),get_user=lambda owner:user if owner==22 else None)
    interaction = SimpleNamespace(user=user,client=bot,response=AsyncMock(),followup=AsyncMock())
    with pytest.MonkeyPatch.context() as m:
        m.setattr(store,'lookup',AsyncMock(return_value=gear(1,600)))
        await cmd.auctionwatch.callback(interaction,'add','1',notes='never broadcast')
        assert interaction.followup.send.await_args.kwargs['ephemeral']
        job = (await store.claim(c,NOW+120))[0]
        await cmd.deliver(bot,*job)
        assert user.send.await_count==1 and 'Valuation unavailable' in user.send.await_args.args[0]
        assert 'never broadcast' not in user.send.await_args.args[0]
        await cmd.auctionwatch.callback(interaction,'list')
        assert 'DM failed' in interaction.followup.send.await_args.args[0]
        assert not await store.claim(c,NOW+60)


@isolated
async def test_manual_fallback_and_private_delivery(c,another):
    await prepare(c)
    user = SimpleNamespace(id=33, send=AsyncMock())
    bot = SimpleNamespace(pool=Pool(c), get_user=lambda owner:user if owner==33 else None)
    interaction = SimpleNamespace(user=user,client=bot,response=AsyncMock(),followup=AsyncMock())
    with pytest.MonkeyPatch.context() as m:
        m.setattr(store,'lookup',AsyncMock(return_value=None))
        await cmd.auctionwatch.callback(interaction,'add','19',end_utc=NOW+800)
        assert 'manual end' in interaction.followup.send.await_args.args[0]
        job = (await store.claim(c,NOW+120))[0]
        await cmd.deliver(bot,*job)
        user.send.assert_awaited_once()
        w = (await store.watches(c,33))[0]
        assert w['delivered'] and not w['pending'] and not w['failed']
        assert await store.observe(c,w,gear(19,2000),None,NOW+150)
        assert not await store.claim(c,NOW+150)
        assert (await store.claim(c,NOW+1100))[0][1]==['15 min']


@isolated
async def test_targeted_refresh_shared_per_id(c,another):
    await prepare(c)
    for owner in [11,12]:
        await store.save(c,owner,1,NOW,add=True,data=gear(),maximum=150,ceiling=True,
                         fifteen=False,notes=str(owner))
    with pytest.MonkeyPatch.context() as m:
        lookup = AsyncMock(return_value=gear(1,2000,2))
        m.setattr(store,'lookup',lookup)
        await store.refresh_one(Pool(c),NOW+900)
        await store.refresh_one(Pool(c),NOW+910)
        lookup.assert_awaited_once()
        jobs = await store.claim(c,NOW+920)
        assert len(jobs)==2
        for w,reasons,_ in jobs:
            assert reasons==['observed bid above maximum']
            assert w['notes']==str(w['owner_id']) and w['maximum']==150
        assert not await store.claim(c,NOW+1200)


@isolated
async def test_removed_or_completed_before_delivery(c,another):
    await prepare(c)
    for aid in [1,2]:
        await store.save(c,10,aid,NOW,add=True,data=gear(aid,600))
    jobs = await store.claim(c,NOW)
    await store.remove(c,10,1)
    await c.execute("INSERT INTO auction_raw(id,payload) VALUES(2,'{}')")
    user = SimpleNamespace(send=AsyncMock())
    bot = SimpleNamespace(pool=Pool(c),get_user=lambda owner:user)
    for job in jobs:
        await cmd.deliver(bot,*job)
    user.send.assert_not_awaited()
