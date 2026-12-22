import asyncio
import json
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from test_auction_database import cluster, isolated
from commands.market import COMMANDS, authorised, details, summary
from constants import GUILD_ID
from utils import market_source as src
from utils.api import TornError, client
from utils.auction_analysis import migrate_analysis, process_batch
from utils.auction_queries import Filters
from utils.live_market import claim, configure, migrate, prune, publish
from utils.market_queries import compare, search, coverage, count_current

NOW = int(time.time())
UID = 22030974566
ROOT = 'https://api.torn.com/v2/market/23/'
ITEM = dict(id=23, name='Benelli M1 Tactical', type='Primary')
BONUSES = [dict(title='Warlord', value=15), dict(title='Focus', value=3)]
GEAR = dict(uid=UID, stats=dict(damage=46.49, accuracy=69.08, armor=None, quality=115.65),
            bonuses=BONUSES, rarity='yellow')


def market(price=500, stamp=NOW, total=1, link=None, **attrs):
    listing = dict(price=price, amount=1, item_details={**GEAR, **attrs})
    return dict(itemmarket=dict(item=ITEM, listings=[listing] if total else [],
                                cache_timestamp=stamp, cache_delay=3600),
                _metadata=dict(total=total, links=dict(prev=None, next=link)))


def auctions(ids=(1,), bids=1, stamp=NOW, link=None):
    rows = [dict(id=i, price=100*bids, bids=bids, timestamp=NOW+300,
                 item={**ITEM, **GEAR, 'sub_type':'Shotgun'}) for i in ids]
    return dict(auctionhouse=rows, auctionhouse_timestamp=stamp, auctionhouse_delay=900,
                _metadata=dict(links=dict(prev=None, next=link)))


async def collect(*pages, source='market'):
    return await src.scan(source,23,fetch=AsyncMock(side_effect=pages),pause=0)


def test_market_offset_and_uid():
    result = asyncio.run(collect(market(total=2,link=ROOT+'itemmarket?offset=1&limit=100'),
                                 market(total=2,uid=UID+1)))
    assert result.error is None and result.pages==2
    assert result.rows[UID]['bonuses']==BONUSES and result.rows[UID]['armour'] is None
    assert len(result.rows)==2


def test_optional_fields():
    result = asyncio.run(collect(market(stats=None,bonuses=[],rarity=None)))
    assert result.rows[UID]['quality'] is None and not result.error


def test_filtered_link_and_first_page_boundary():
    first = market(total=2, link=ROOT+'itemmarket?bonus=Warlord&offset=1')
    result = asyncio.run(src.scan('market',23,'Warlord',pause=0,
                         fetch=AsyncMock(side_effect=[first,market(total=2,uid=UID+1)])))
    assert result.pages==2 and result.error is None
    first['_metadata']['links']['prev'] = ROOT+'itemmarket?offset=1'
    assert asyncio.run(collect(first)).error


def test_legacy_price_reuses_unfiltered_head(monkeypatch):
    from utils import items
    monkeypatch.setattr(items,'get_api_key',lambda purpose:'fixture')
    monkeypatch.setattr(src,'get_api_key',lambda purpose:'fixture')
    monkeypatch.setattr(src,'_heads',src.OrderedDict())
    monkeypatch.setattr(src,'get_json',AsyncMock(return_value=market()))
    async def scenario():
        assert await items.fetch_item_market_price('23') == (500,1)
        assert (await src.scan('market',23)).rows[UID]['price']==500
        assert src.get_json.await_count==1
    asyncio.run(scenario())


@pytest.mark.parametrize('page', [market(total=67),market(uid=None),market(uid=True),
                                   market(link='https://example.com/?offset=1'),
                                   market(link=ROOT+'itemmarket?offset=0'),
                                   market(link=ROOT+'itemmarket?offset=10'),
                                   market(stamp=NOW+7200),{}, TornError('private')])
def test_unverified_pages(page):
    result = asyncio.run(collect(page))
    assert result.error and 'private' not in result.error


@pytest.mark.parametrize('second',[market(total=2,uid=UID+1,stamp=NOW-1),
                                    market(total=2),TornError('timeout')])
def test_partial(second):
    result = asyncio.run(collect(market(total=2,link=ROOT+'itemmarket?offset=1'),second))
    assert result.error and UID in result.rows


def test_cap():
    pages = [market(total=4,uid=UID+i,link=ROOT+f'itemmarket?offset={i+1}') for i in range(3)]
    assert asyncio.run(collect(*pages)).error=='page cap'


def test_inclusive_timestamp():
    link = ROOT+f'auctionhouse?cat=ongoing&sort=asc&from={NOW+300}&to=4102444800'
    result = asyncio.run(collect(auctions(link=link), auctions((1,2)), source='auction'))
    assert not result.error and len(result.rows)==2 and result.rows[2]['subtype']=='Shotgun'
    stalled = asyncio.run(collect(auctions(link=link),auctions(link=link),source='auction'))
    assert stalled.error


def test_commands_and_permissions():
    assert {c.name for c in COMMANDS}=={'marketsearch','marketwatch','marketcompare','marketstatus','liveauctions'}
    for guild,manage,expected in [(GUILD_ID,False,False),(1,True,False),(GUILD_ID,True,True)]:
        assert authorised(SimpleNamespace(guild_id=guild,permissions=SimpleNamespace(manage_guild=manage)))==expected


def test_shared_head_and_budget(monkeypatch):
    async def scenario():
        monkeypatch.setattr(src,'get_api_key',lambda purpose:'fixture')
        monkeypatch.setattr(src,'_heads',src.OrderedDict())
        assert src.get_json.__self__ is client and client.limit==30
        async def get(url):
            assert 'limit=100' in url
            await client.reserve()
            return market()
        monkeypatch.setattr(src,'get_json',AsyncMock(side_effect=get))
        monkeypatch.setattr(client,'calls',type(client.calls)())
        await asyncio.gather(src.fetch_page('market',23),src.fetch_page('market',23))
        await src.fetch_page('market',23,bonus='Any')
        assert len(client.calls)==2
        assert 'bonus=Any' in src.get_json.call_args.args[0]
    asyncio.run(scenario())


async def init(conn):
    await migrate_analysis(conn)
    await migrate(conn)
    await configure(conn,23,3,None)


async def refresh(conn, *pages, source='market'):
    await conn.execute("UPDATE market_scan SET due=now()-interval '1 day' WHERE source=$1",source)
    job = await claim(conn)
    assert job['source']==source
    assert await publish(conn,job,await collect(*pages,source=source))


@isolated
async def test_migration_and_recovery(conn, another):
    await conn.execute("""UPDATE auction_live_state SET cursor_to=123,recovery_floor=100,
                          recovery_head=150 WHERE stream='primary'""")
    await init(conn)
    await migrate(conn)
    assert await conn.fetchval('SELECT max(version) FROM market_schema_version')==5
    assert await conn.fetchval("SELECT cursor_to FROM auction_live_state WHERE stream='primary'")==123
    job = await claim(conn)
    other = await another()
    try:
        assert (await claim(other))['source']!=job['source']
        assert not await claim(other)
        await other.execute("UPDATE market_scan SET due=now() WHERE lease=$1",job['lease'])
        retry = await claim(other)
        assert retry['lease']!=job['lease']
        assert not await publish(conn,job,await collect(auctions(),source='auction'))
        await configure(other,23,1,None,remove=True)
        assert not await publish(conn,retry,await collect(auctions(),source='auction'))
        assert not await claim(conn)
    finally:
        await other.close()


@isolated
async def test_feed_health_at_rollover(conn, another):
    from utils.market_queries import feed_health
    await init(conn)
    async with conn.transaction():
        for source,window in [('market',7200),('auction',1800)]:
            await conn.execute("""UPDATE market_scan SET error=NULL,due=now(),delay=9000,
                stamp=floor(extract(epoch from now()))::bigint-$1::bigint WHERE source=$2""",window,source)
            row = await coverage(conn,source)
            assert row['usable']==row['due']==1 and '1/1 fresh and complete' in feed_health(row)
            await conn.execute("UPDATE market_scan SET stamp=stamp-1 WHERE source=$1",source)
            row = await coverage(conn,source)
            assert row['stale']==1 and row['usable']==row['incomplete']==0
            await conn.execute("""UPDATE market_scan SET stamp=floor(extract(epoch from now())),
                error='mixed publications', due=now()+interval '1 hour' WHERE source=$1""",source)
            row = await coverage(conn,source)
            assert row['usable']==row['stale']==row['due']==0 and row['incomplete']==1


@isolated
async def test_price_history_and_absence(conn, another):
    await init(conn)
    await refresh(conn,market())
    await refresh(conn,market())
    await refresh(conn,market(price=600))
    await refresh(conn,market(price=600,rarity='red'))
    await refresh(conn,TornError('failed'))
    await refresh(conn,market(total=0,link='bad'))
    await refresh(conn,market(stamp=NOW-10,total=0))
    assert (await coverage(conn,'market'))['incomplete']==1
    rows = await search(conn,'market',Filters(item='23',bonus='Warlord',bonus_min=14,bonus_max=15,
                         secondary='Focus',min_price=600,damage=46,uid=str(UID),rarity='red'))
    assert '600' in details(rows[0]) and rows[0]['error']
    assert not await search(conn,'market',Filters(bonus='Focus',bonus_min=10))
    changes = json.loads(await conn.fetchval('SELECT changes FROM market_listing'))
    assert len(changes)==2 and changes[-1]['data']['price']==500
    await refresh(conn,market(total=0))
    assert not await count_current(conn,'market')
    assert await conn.fetchval('SELECT observed FROM market_listing') is False
    assert await conn.fetchval('SELECT status FROM market_status')=='no longer observed'
    await prune(conn)
    assert await conn.fetchval('SELECT count(*) FROM market_listing')==1


@isolated
async def test_bids_and_completion(conn, another):
    await init(conn)
    for i in range(13):
        await refresh(conn,auctions(bids=i),source='auction')
    assert await conn.fetchval('SELECT jsonb_array_length(changes) FROM market_listing')==10
    rows = await search(conn,'auction',Filters(),identity=1)
    assert '12 bids' in details(rows[0])
    await conn.execute("INSERT INTO auction_raw(id,payload) VALUES(1,'{}')")
    assert await conn.fetchval('SELECT status FROM market_status')=='completed record'
    assert not await count_current(conn,'auction')
    assert await process_batch(conn)
    assert await process_batch(conn)
    assert await conn.fetchval('SELECT count(*) FROM auction_facts')==1


@isolated
async def test_comparable_sale(conn, another):
    await init(conn)
    await refresh(conn,market())
    for i,attrs in enumerate([{},dict(rarity='red'),dict(id=24),dict(bonuses=BONUSES[:1]),
                               dict(stats=dict(quality=150)),dict(bonuses=[*BONUSES,dict(title='Extra')])],1):
        raw = dict(id=i,item={**ITEM,**GEAR,**attrs},price=300,bids=2,buyer=dict(id=5),timestamp=NOW-100)
        await conn.execute('INSERT INTO auction_raw(id,payload) VALUES($1,$2)',i,json.dumps(raw))
    await process_batch(conn)
    await process_batch(conn)
    row = (await search(conn,'market',Filters()))[0]
    result = await compare(conn,row)
    assert result[0]['n']==1 and result[0]['median']==300
    assert 'Small sample' in summary(*result,500)


@isolated
async def test_ranked_watch_and_retention(conn, another):
    await init(conn)
    await configure(conn,23,5,'Ranked')
    await refresh(conn,market(stats=dict(armor=45,quality=108),bonuses=[]))
    assert await search(conn,'market',Filters(armour=45))
    await configure(conn,23,3,'Warlord')
    assert await conn.fetchval('SELECT status FROM market_status')=='unknown'
    await refresh(conn,auctions(),source='auction')
    assert await count_current(conn,'auction')==1
    await conn.execute("""UPDATE market_listing SET data=jsonb_set(data,'{ends}','100')
                          WHERE source='auction'""")
    assert not await count_current(conn,'auction')
    assert await conn.fetchval("SELECT status FROM market_status WHERE source='auction'")=='expired'
    await conn.execute("UPDATE market_listing SET last_seen=now()-interval '31 days'")
    await prune(conn)
    assert not await conn.fetchval('SELECT count(*) FROM market_listing')


@isolated
async def test_publish_rollback(conn, another):
    await init(conn)
    job = await claim(conn)
    result = await collect(auctions(),source='auction')
    result.delay = 2**40
    with pytest.raises(Exception, match='out of int32 range'):
        await publish(conn,job,result)
    assert not await conn.fetchval('SELECT count(*) FROM market_listing')
    assert await conn.fetchval('SELECT true FROM market_scan WHERE lease=$1',job['lease'])
