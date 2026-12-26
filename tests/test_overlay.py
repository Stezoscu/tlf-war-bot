import asyncio
import os
import subprocess
import time
from unittest.mock import AsyncMock, patch, Mock

import pytest
from aiohttp.test_utils import TestClient, TestServer

from test_auction_database import isolated,cluster
from test_auction_watch import gear,Pool
from test_live_market import auctions,refresh,market,UID
from test_trading_ledger import setup
from utils import overlay,auction_watch,check_loops,shoplifting
from utils.dashboard import Dashboard

NOW=int(time.time())
DOMAIN='example.up.railway.app'
HEAD={'Host':DOMAIN,'X-Forwarded-Proto':'https'}
ROW=dict(source='auction',auction=1,name='Benelli M1 Tactical',price=150)
EV=dict(net=115_000_000,gross=120_000_000,supported=True,fair=130_000_000,matches=15,
        liquidity='Active',confidence='High')
X=dict(gear(1,remaining=500),source='auction',stamp=NOW,identity=1,price=80_000_000)
PROFILE=dict(strategy=dict(owned=[],targets=[dict(model=X['name'],maximum=100_000_000)]))


def test_indicative_and_colour():
    def show(price,settings=PROFILE,**attrs):
        return overlay.panel(dict(X,**attrs),dict(price=price),dict(evidence=EV),settings,NOW)
    out=show(90_000_000)
    assert out['tone']=='purple' and out['profit']==25_000_000 and out['cached']==80_000_000
    assert show(90_000_000,{})['tone']=='green'
    assert show(90_000_000,ends=NOW+1000)['tone']=='amber'
    assert show(101_000_000)['tone']=='red'
    assert show(90_000_000,stamp=NOW-1801)['tone']=='grey'
    assert show(70_000_000)['ceiling'] is None
    assert show(90_000_000,source='market')['tone']=='grey'
    assert show(90_000_000,dict(PROFILE,policy=dict(limit=1)))['tone']=='blue'
    assert X['price']==80_000_000


@isolated
async def test_access_and_confirmed_changes(c,another):
    await setup(c)
    await refresh(c,auctions(),source='auction')
    await refresh(c,market(uid=UID+5))
    service=Dashboard(Pool(c),DOMAIN)
    service.ready=True
    async with TestClient(TestServer(service.app)) as client:
        async def send(token,body,status=200,op='assess'):
            r=await client.post(overlay.PATH+op,json=body,headers={**HEAD,'Authorization':'Overlay '+token})
            assert r.status==status,(op,r.status,await r.text())
            return await r.json()
        source=await client.get('/market-intelligence.user.js',headers=HEAD)
        assert source.status==200 and '@version' in await source.text()
        a,b=service.overlay.issue(1),service.overlay.issue(2)
        await send('fake',{},401)
        await send(a,dict(rows=[ROW]*21),400)
        await send(a,dict(rows=[ROW],owner=2),400)
        await send(a,dict(rows=[dict(source='auction',name='Test',circulation=1)]),400)
        payload=dict(rows=[ROW,dict(ROW,uid=42),dict(ROW,name='Axe'),
                          dict(source='market',uid=UID+5,name=ROW['name'],price=500)])
        rows=(await send(a,payload))['rows']
        assert rows[1:3]==[None,None] and rows[3]['cached']==500 and 'ticket' not in rows[3]
        assert rows[0]['tone']=='grey' and rows[0]['watch'] is None
        change=dict(confirm=True,action='register',ticket=rows[0]['ticket'],purpose='personal',
                    maximum=600,committed=200,bid=True,fifteen=True,five=True,ceiling=True)
        await send(b,change,400,'watch')
        await send(a,dict(change,confirm=False),400,'watch')
        assert not await auction_watch.watches(c,1)
        await send(a,change,200,'watch')
        await send(a,change,400,'watch')
        row=(await send(a,payload))['rows'][0]
        assert row['watch']['maximum']==600 and 'notes' not in row['watch']
        assert not (await send(b,payload))['rows'][0]['watch']
        await send(a,dict(change,ticket=row['ticket'],action='amend',maximum=700),200,'watch')
        row=(await send(a,payload))['rows'][0]
        assert row['watch']['maximum']==700
        await send(a,dict(ticket=row['ticket'],action='unwatch',confirm=True),200,'watch')
        assert not await auction_watch.watches(c,1)
        await send(a,payload)
        await send(a,payload,429)
        service.overlay.revoke(1)
        await send(a,payload,401)
        service.overlay.issue(2)
        await send(b,payload,401)


def test_silent_until_trigger():
    async def scenario():
        bot=Mock(wait_until_ready=AsyncMock())
        channel=Mock(send=AsyncMock())
        with patch.object(check_loops.discord.utils,'get',return_value=channel),patch.object(
                check_loops,'get_api_key',return_value=True),patch.object(check_loops,'log_point_price'),patch.object(
                check_loops,'load_thresholds',return_value={'buy':10,'sell':30}),patch.object(
                check_loops,'get_points_price',AsyncMock(return_value=20)) as price,patch.object(
                check_loops,'load_combined_items_data',return_value={'item':dict(item_id=9,buy=10)}),patch.object(
                check_loops,'fetch_page',AsyncMock(return_value=market(price=20))) as fetch,patch.object(
                check_loops,'alert_states',{}):
            for _ in range(180):
                await check_loops.check_item_prices_loop.coro(bot)
                await check_loops.check_point_market_loop.coro(bot)
            channel.send.assert_not_called()
            fetch.return_value=market(price=5)
            price.return_value=35
            await check_loops.check_point_market_loop.coro(bot)
            await check_loops.check_item_prices_loop.coro(bot)
            assert channel.send.await_count==2
            with patch.object(shoplifting,'first_run',False),patch.object(shoplifting,'last_alerted',set()),patch.object(
                    shoplifting,'load_alerted_shops'),patch.object(shoplifting,'save_alerted_shops'),patch.object(
                    shoplifting,'fetch_shoplifting_data',AsyncMock(return_value={'shoplifting':{'bank':[{'disabled':True}]}})):
                await shoplifting.monitor_shoplifting.coro(bot)
                assert channel.send.await_count==3
    asyncio.run(scenario())


def test_overlay_browser():
    if not os.getenv('MARKET_BROWSER_TEST'):
        pytest.skip('Optional Chrome workflow')
    subprocess.run(['node.exe','tests/overlay-browser.cjs'],timeout=60,check=True)
