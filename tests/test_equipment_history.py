import csv
import io
import json
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from commands.auctions import weaponhistory
from commands.equipment import equipment_text, sales_line
from commands.market import marketsearch, liveauctions, marketcompare
from test_auction_database import cluster, isolated
from test_live_market import UID, NOW, ITEM, GEAR, ROOT, init, refresh, market, auctions
from utils.auction_analysis import process_batch
from utils.auction_live import Worker
from utils.equipment_history import equipment_history, history_csv, difference, sale_summaries


async def complete(c, aid=1, price=300, ago=100, buyer=1, **attributes):
    raw = dict(id=aid, price=price, buyer=dict(id=buyer), bids=3, timestamp=NOW-ago,
               item={**ITEM,**GEAR,**attributes})
    await c.execute('INSERT INTO auction_raw(id,payload) VALUES($1,$2)', aid,json.dumps(raw))
    await process_batch(c)
    await process_batch(c)


@isolated
async def test_unified_order_and_sale_changes(c, another):
    await init(c)
    await complete(c, 3, 350, 30)
    await complete(c, 2, 250, 100)
    await refresh(c, auctions(ids=(3,),stamp=NOW-90),source='auction')
    await refresh(c, auctions(ids=(3,),bids=2,stamp=NOW-80),source='auction')
    await refresh(c, market(500, NOW-20))
    await refresh(c, market(475, NOW-10))
    await refresh(c, market(475, NOW-10))
    history = await equipment_history(c, UID)
    assert [e['kind'] for e in history.events]==['sale','bid','bid','sale','ask','ask']
    assert [e['delta'] for e in history.events]==[None,None,100,100,None,-25]
    assert [e['linked'] for e in history.events]==[False,True,True,True,False,False]
    assert history.sale['n']==2 and history.sale['price']==350
    text = ' '.join(equipment_text(history,10))
    assert 'vs last sale +125' in text and 'linked completion' in text
    assert 'Warlord 15' in text and 'Focus 3' in text


@isolated
async def test_disappearance_relisting_and_partial_scan(c, another):
    await init(c)
    await refresh(c,market(stamp=NOW-50))
    await refresh(c,market(stamp=NOW-40,total=2,uid=UID+1,link=ROOT+'itemmarket?offset=1'),
                  market(stamp=NOW-39,total=2,uid=UID+2))
    history = await equipment_history(c,UID)
    assert history.listings[0]['status']=='observed' and 'market scan incomplete.' in history.notes
    await refresh(c,market(total=0,stamp=NOW-30))
    await refresh(c,market(total=0,stamp=NOW-20))
    missing = await equipment_history(c,UID)
    assert not missing.sale and missing.events[-1]['kind']=='disappeared'
    assert missing.events[-1]['at']==NOW-30
    await refresh(c,market(stamp=NOW-10))
    await refresh(c,market(price=900,stamp=NOW-100))
    history = await equipment_history(c,UID)
    assert [e['kind'] for e in history.events]==['ask','disappeared','ask']
    assert history.events[-1]['delta'] is None and not history.sale
    assert history.listings[0]['data']['price']==500


@isolated
async def test_unconfirmed_and_conflicting_equipment(c, another):
    await init(c)
    await complete(c,buyer=0,stats=None,bonuses=None)
    await refresh(c,auctions(stamp=NOW-2200),source='auction')
    await refresh(c,market(rarity='red',stats=None,bonuses=[]))
    history = await equipment_history(c,UID)
    assert not history.sale
    assert history.events[1]['kind']=='unknown outcome' and history.events[1]['linked']
    text = ' '.join(equipment_text(history,10))
    assert 'Conflicting' in text and 'stale' in text and 'No confirmed sales' in text


@isolated
async def test_mismatched_uid_and_separate_auctions(c, another):
    await init(c)
    await refresh(c,auctions(ids=(1,2),stamp=NOW-200),source='auction')
    await complete(c,uid=UID+1)
    history = await equipment_history(c,UID)
    assert not history.sale and all(not e['linked'] and e['delta'] is None for e in history.events)
    assert 'Association withheld' in ' '.join(history.notes)
    assert (await equipment_history(c,UID+1)).sale['n']==1


@isolated
async def test_tied_sales_and_older_cached_ask(c, another):
    await init(c)
    await complete(c)
    assert difference({'item_id':23,'price':600},(await sale_summaries(c,[UID]))[UID],NOW-101) is None
    await complete(c,2,400)
    history = await equipment_history(c,UID)
    assert history.sale['price'] is None and history.sale['n']==2
    assert all(e['delta'] is None for e in history.events)
    assert 'ambiguous' in sales_line(UID,history.sale)
    await complete(c,3,500,ago=50)
    assert (await equipment_history(c,UID)).events[-1]['delta'] is None


@isolated
async def test_armour_and_legacy_missing_timestamp(c, another):
    await init(c)
    await refresh(c,market(stats={'armor':35,'quality':122},bonuses=[]))
    await c.execute("UPDATE market_listing SET observed=false")
    history = await equipment_history(c,UID)
    text = ' '.join(equipment_text(history,10))
    assert 'armour 35' in text and 'disappearance time unavailable' in text
    assert 'outcome unknown' in text and not history.sale


@isolated
async def test_export_bounds_and_safe_text(c, another):
    await init(c)
    await complete(c,name='=1+1')
    await refresh(c,market())
    history = await equipment_history(c,UID)
    with pytest.raises(ValueError):
        history_csv(history,501)
    def read(limit):
        return list(csv.DictReader(io.StringIO(history_csv(history,limit).decode('utf-8-sig'))))
    assert len(read(1))==1 and read(1)[0]['event']=='ask'
    assert read(2)[0]['name']=="'=1+1"
    assert all(r['observed_utc'] and r['source_utc'] for r in read(2))
    assert not (await equipment_history(c,UID+100)).events


@isolated
async def test_equipment_commands(c, another):
    await init(c)
    await complete(c,2)
    await refresh(c,market())
    await refresh(c,auctions(),source='auction')
    class Pool:
        @asynccontextmanager
        async def acquire(self,**kwargs):
            yield c
    for cmd,args in [(weaponhistory,dict(uid=str(UID),export=True,limit=500)),
                     (marketsearch,{}),(liveauctions,{}),
                     (marketcompare,dict(source='market',identifier=str(UID)))]:
        interaction = SimpleNamespace(client=SimpleNamespace(pool=Pool(),live=Worker()),
                                      response=AsyncMock(),followup=AsyncMock())
        await cmd.callback(interaction,**args)
        call = interaction.followup.send.await_args
        assert 'last $300' in call.args[0] and call.kwargs['ephemeral']
        if cmd is weaponhistory:
            assert call.kwargs['files'][0].filename=='equipment-history.csv'
        else:
            assert 'vs last' in call.args[0]
