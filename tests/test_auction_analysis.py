import asyncio
import csv
import io
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from test_auction_database import cluster, isolated, step, ready, page, state, BASE, NOW
from utils.auction_analysis import migrate_analysis, normalise, process_batch
from utils.auction_live import store_rows, Worker
from utils.auction_queries import (Filters, describe_sales, export_csv, find_sales,
                                   price_changes, CSV_MAX)

FIXTURE = json.loads((Path(__file__).parent/'fixtures'/'auction_100.json').read_text())['auctionhouse']


def sale(i=1, price=100, ts=NOW-120):
    return dict(id=i, timestamp=ts, buyer={'id': 77, 'name':'private'}, price=price, bids=2,
                item=dict(id=123, name='Example', type='Weapon', sub_type='Rifle', uid=22168298175,
                          rarity='orange', stats=dict(damage=63, accuracy=71.5, quality=152),
                          bonuses=[dict(title='First', value=8), dict(title='Second',value=17)]))


def test_real_normalisation():
    facts = [normalise(r['id'], r, NOW) for r in FIXTURE]
    assert len(facts) == 100 and all(f['sold'] for f in facts)
    assert any(f['armour'] and f['category']=='Armor' for f in facts)
    assert any(f['category']=='Collectible' and f['damage'] is None and not f['bonuses'] for f in facts)
    assert any(len(f['bonuses']) > 1 for f in facts)
    assert all('buyer' not in f and 'seller' not in f for f in facts)


@pytest.mark.parametrize('change', [dict(timestamp=1),dict(timestamp=NOW+61),dict(timestamp='invalid'),
                                    dict(price=0), dict(price=True),dict(bids=0),dict(buyer=None),
                                    dict(buyer={}),dict(buyer={'id':0}),dict(id=2),
                                    dict(sold=False),dict(status='unsold')])
def test_ineligible(change):
    row = sale()
    row.update(change)
    assert not normalise(1, row, NOW)['sold']


@pytest.mark.parametrize('kw', [dict(bonus_min=1),dict(min_price=33,max_price=4),
                                dict(since='2024-02-30'),dict(days=0),dict(uid='2; DROP TABLE'),
                                dict(days=1,since='2024-02-01'),dict(damage=float('nan')),
                                dict(secondary='B'),dict(since='2026-01-01',until='2025-01-01')])
def test_filter_validation(kw):
    with pytest.raises(ValueError):
        Filters(**kw)


def test_bind_and_limit():
    sql,args = Filters(item="a' OR true --").where()
    assert "a'" not in sql and "a' OR true --" in args
    for limit,sort in [(CSV_MAX+1,'recent'), (0,'recent'),(2,'price;drop')]:
        with pytest.raises(ValueError):
            asyncio.run(find_sales(None, Filters(), limit, sort))


def test_statistics_and_chart(tmp_path, monkeypatch):
    monkeypatch.setenv('MPLCONFIGDIR', str(tmp_path))
    from commands.auctions import chart_bytes, stats_text
    rows = [dict(price=i*10,ended=NOW-i*86400*4) for i in range(1,11)]
    s = describe_sales(rows, NOW)
    assert (s['median'], s['mean'], s['q1'], s['q3']) == (55,55,32.5,77.5)
    assert (s['minimum'],s['maximum'],s['recent'],s['latest']) == (10,100,7,NOW-4*86400)
    assert s['trend'] == -62.5 and not s['small']
    one = describe_sales(rows[:1], NOW)
    assert one['q1'] == one['q3'] == 10 and one['trend'] is None
    assert 'Small sample' in stats_text(one)
    assert describe_sales([], NOW) is None
    assert chart_bytes(rows).read(4) == b'\x89PNG'


def test_export_and_privacy():
    row = normalise(1, sale(), NOW)
    row.update(name=' =DANGEROUS()',bonuses=['First 8','Second 17'])
    result = list(csv.DictReader(io.StringIO(export_csv([row]).decode('utf-8-sig'))))[0]
    assert result['name'].startswith("'") and 'buyer' not in result
    assert result['bonuses'] == 'First 8 | Second 17'
    assert result['completed_utc'].endswith('+00:00')
    with pytest.raises(ValueError):
        export_csv([row]*(CSV_MAX+1))


@isolated
async def test_historical_resume_and_incremental(c, another):
    await store_rows(c, [sale(10), sale(20), sale(30), sale(40)])
    await migrate_analysis(c)
    await process_batch(c,2)
    await process_batch(c,2)
    assert await c.fetchval('SELECT cursor_id FROM auction_index_state') == 20
    # Late IDs on either side of the cursor and beyond initial high key.
    await store_rows(c, [sale(3),sale(25),sale(100),sale(10)])
    assert await c.fetchval('SELECT count(*) FROM auction_pending') == 3
    db = await another()
    try:
        await migrate_analysis(db)
        for _ in range(6):
            if not await process_batch(db, 2):
                break
        assert not await process_batch(db)
        s = await db.fetchrow('SELECT * FROM auction_index_state')
        assert s['processed'] == s['original_count']+s['dequeued'] == s['sales'] == 7
        assert await db.fetchval('SELECT count(*) FROM auction_bonus') == 14
        assert await db.fetchval('SELECT count(*) FROM auction_pending') == 0
        assert await db.fetchval('SELECT max(version) FROM market_schema_version') == 4
    finally:
        await db.close()


@isolated
async def test_analytics_queries(c, another):
    extra = sale(3, 300, NOW-300)
    extra['item']['bonuses'][0]['value'] = 23
    collectible = sale(4,400)
    collectible['item'] = dict(id=11, name='Stamp',type='Collectible')
    armor = sale(5)
    armor['item'] = dict(id=12, name='Helmet', type='Armor',stats={'armor': 41})
    unsold = sale(6,999)
    unsold['buyer'] = None
    await store_rows(c,[sale(1,200,NOW-20),sale(2,100),extra,collectible,armor,unsold,sale(7,10,1)])
    await migrate_analysis(c)
    await process_batch(c)
    await process_batch(c)
    filters = Filters(item='EXAMPLE',category='rifle',bonus='first',secondary='Second',
                      bonus_min=8,bonus_max=10,quality=150,accuracy=70,damage=60,
                      rarity='Orange',min_price=50,max_price=250,min_bids=2,days=10)
    rows = await find_sales(c,filters)
    assert [r['id'] for r in rows] == [1,2]
    assert rows[0]['bonuses'] == ['First 8','Second 17']
    assert not await find_sales(c,Filters(bonus='First',bonus_min=16,bonus_max=18))
    assert not await find_sales(c,Filters(item="Example' OR true --"))
    assert len(await find_sales(c, Filters(item='123'))) == 3
    assert (await find_sales(c,Filters(armour=40)))[0]['name'] == 'Helmet'
    assert (await find_sales(c,Filters(category='Collectible')))[0]['name'] == 'Stamp'
    history = await find_sales(c,Filters(uid='22168298175'))
    assert price_changes(history) == [100,-200,None]
    assert price_changes([history[0],history[0]]) == [None,None]
    assert (await find_sales(c,Filters(),1,'highest'))[0]['id'] == 4
    assert (await find_sales(c,Filters(),1,'oldest'))[0]['id'] == 3
    assert len(await find_sales(c,Filters(),10,stats=True)) == 5
    assert await c.fetchval('SELECT ended IS NULL FROM auction_facts WHERE id=7')
    assert await c.fetchval('SELECT count(*) FROM auction_raw') == 7


@isolated
async def test_live_collector_compatibility(c, another):
    await ready(c)
    await migrate_analysis(c)
    await process_batch(c)
    before = await c.fetchrow('SELECT * FROM auction_backfill')
    response = page((2,NOW),(1,BASE),(3,BASE-4000))
    response['auctionhouse'][0] = sale(2,200,NOW)
    await step(c,response)
    saved = await state(c)
    assert saved['covered_through'] == NOW
    assert await c.fetchval('SELECT count(*) FROM auction_pending') == 2
    await process_batch(c)
    assert (await find_sales(c,Filters()))[0]['id'] == 2
    assert await state(c) == saved
    assert await c.fetchrow('SELECT * FROM auction_backfill') == before


@isolated
async def test_queue_rollback(c, another):
    await migrate_analysis(c)
    await process_batch(c)
    await store_rows(c,[sale()])
    with pytest.raises(RuntimeError):
        async with c.transaction():
            assert await process_batch(c)
            raise RuntimeError
    assert await c.fetchval('SELECT count(*) FROM auction_pending') == 1
    assert await c.fetchval('SELECT processed FROM auction_index_state') == 0
    assert await process_batch(c)


@isolated
async def test_offline_discord_responses(c, another):
    from commands.auctions import COMMANDS, suggest
    from contextlib import asynccontextmanager
    import commands.auctions as commands
    await store_rows(c, [sale(),sale(2,95,NOW-500)])
    await migrate_analysis(c)
    await process_batch(c)
    await process_batch(c)
    class Pool:
        @asynccontextmanager
        async def acquire(self, **kwargs):
            yield c
    bot = SimpleNamespace(pool=Pool(),live=Worker())
    def interaction():
        return SimpleNamespace(client=bot,response=AsyncMock(), followup=AsyncMock(),
                               data={'options':[{'focused':True,'name':'item'}]})
    assert (await suggest(interaction(),'exa'))[0].value == 'Example'
    for command, kwargs in zip(COMMANDS, [dict(export=True,limit=500),dict(chart=True),
                                         dict(uid='22168298175'),{}]):
        assert len(command.parameters) <= 25
        i = interaction()
        await command.callback(i, **kwargs)
        call = i.followup.send.await_args
        assert call.kwargs['ephemeral'] and len(call.args[0]) <= 2000
        assert 'Partial data' in call.args[0] and 'unavailable or timed out' not in call.args[0]
        if command in COMMANDS[:2]:
            assert call.kwargs['files']
        if command is commands.auctionstatus:
            assert 'Normalised 2' in call.args[0]
