import asyncio
import time
from collections import deque
from unittest.mock import AsyncMock,patch

import pytest

from test_auction_database import cluster,isolated
from test_live_market import auctions,refresh
from test_trading_ledger import setup
from test_auction_watch import Pool
from utils import active_index as ix, overlay, auction_watch
from utils.dashboard_views import page
from utils.overlay_match import match

NOW=int(time.time())
VISIBLE=dict(source='auction',item_id=9,name='Scimitar',seller='Legendary87',
             damage=49.71,accuracy=64.28,price=14861975,approx=NOW+6600)


def snapshot(ids=(901,)):
    data=auctions(ids=ids,stamp=NOW-900)
    for r in data['auctionhouse']:
        r.update(price=14000000,timestamp=NOW+6500,seller=dict(id=45,name='Legendary87'))
        r['item'].update(id=9,uid=500000+r['id'],name='Scimitar',rarity='orange',
                         stats=dict(damage=49.71,accuracy=64.28,quality=145),
                         bonuses=[dict(title='Disarm',value=8)])
    return data


def test_shared_supplementary_budget():
    t=time.monotonic()
    with patch.object(ix.finder,'REQUESTS',deque()),patch.object(ix.finder.client,'calls',deque([t]*18)):
        assert not ix.admit(True)
        assert all(ix.admit(False) for _ in range(5))
        assert not ix.admit(False)
        ix.finder.REQUESTS.clear()
        ix.finder.client.calls.extend([t]*5)
        assert not ix.admit(False)


def test_atomic_snapshot_and_dedup():
    async def scenario():
        index=ix.Index()
        with patch.object(ix.finder,'retrieve',AsyncMock(return_value=snapshot())),patch.object(
                ix.finder,'REQUESTS',deque()) as calls:
            await asyncio.gather(index.target(9),index.target(9))
            assert len(calls)==1 and index.scope(9,NOW)[0]==NOW-900
            assert not index.scope(9,NOW+901)[0]
        first=snapshot()
        first['_metadata']['links']['next']=('https://api.torn.com/v2/market/9/auctionhouse?'
            f'cat=ongoing&from={NOW+6500}&limit=100')
        second=snapshot((901,902))
        second['_metadata']['total']=first['_metadata']['total']=2
        stamp,rows,n=await ix.publication(9,AsyncMock(side_effect=[first,second]))
        assert n==2 and len(rows)==2
        second['auctionhouse_timestamp']+=1
        with pytest.raises(ValueError):
            await ix.publication(9,AsyncMock(side_effect=[first,second]))
        index.publish(stamp,rows)
        candidates=index.candidates(VISIBLE,{},NOW)
        assert match(VISIBLE,candidates,NOW)[1]=='Ambiguous'
        assert match(dict(VISIBLE,auction=901),candidates,NOW)[1]=='Verified'
        for r in [dict(VISIBLE,seller_id=46),dict(VISIBLE,seller='Other'),
                  dict(VISIBLE,approx=NOW+300),dict(VISIBLE,seller='')]:
            assert match(r,[rows[901]],NOW)[1]!='Identified'
    asyncio.run(scenario())


@isolated
async def test_active_outside_watchlist(c,another):
    await setup(c)
    await c.execute("""INSERT INTO auction_facts(id,item_id,name,category,sold,ended)
                        VALUES(780,9,'Scimitar','Weapon',true,$1)""",NOW-400)
    index=ix.Index()
    with patch.object(overlay,'active',index),patch.object(ix.finder,'REQUESTS',deque()),patch.object(
            ix.finder,'retrieve',AsyncMock(return_value=snapshot())) as fetch:
        await overlay.prepare(Pool(c),[VISIBLE,VISIBLE])
        await overlay.prepare(Pool(c),[VISIBLE])
        assert fetch.await_count==1
        x=(await overlay.batch(c,11,[VISIBLE],NOW))[0]
        assert x['stage']==3 and x['id']==901 and x['uid']==500901 and x['seller']=='Legendary87'
        assert x['cached']==14000000 and x['bonuses'][0]['value']==8 and x['rarity']=='orange'
        form=dict(confirm=True,ticket=x['ticket'],action='register',maximum=15000000,
                  purpose='personal',committed=0,bid=False,fifteen=True,five=True,ceiling=True)
        assert (await overlay.change(c,11,form,NOW))['saved']
        watches=await auction_watch.watches(c,11)
        assert len(watches)==1 and watches[0]['auction']==901 and 'seller' not in watches[0]['data']
        assert 'Scimitar' in await page(c,11,'test',dict(view='Watches'))
        assert not await c.fetchval('SELECT count(*) FROM market_watch WHERE item_id=9')
        stamp,rows,_=await ix.publication(fetch=AsyncMock(return_value=snapshot()))
        index.publish(stamp,rows)
        x=(await overlay.batch(c,11,[VISIBLE],NOW))[0]
        assert x['stage']==2 and x['watch']['maximum']==15000000
        index.publish(stamp,(await ix.publication(fetch=AsyncMock(return_value=snapshot((901,902)))))[1])
        assert 'ticket' not in (await overlay.batch(c,11,[VISIBLE],NOW))[0]
        with pytest.raises(ValueError):
            await overlay.change(c,11,dict(form,action='amend',ticket=x['ticket']),NOW)


@isolated
async def test_db_first_no_target_when_already_present(c,another):
    await setup(c)
    data=auctions()
    data['auctionhouse'][0]['seller']=dict(name='Owner',id=876)
    await refresh(c,data,source='auction')
    r=dict(source='auction',item_id=23,name='Benelli M1 Tactical',seller_id=876,
           damage=46.49,accuracy=69.08,price=200)
    with patch.object(ix.finder,'retrieve',AsyncMock()) as fetch:
        await overlay.prepare(Pool(c),[r])
        fetch.assert_not_called()
        x=(await overlay.batch(c,1,[r],NOW))[0]
        assert x['origin']=='database' and x['stage']==2 and 'ticket' in x
