import asyncio
import os
import json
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
    assert show(70_000_000)['ceiling']==100_000_000 and not show(70_000_000)['price_verified']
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
        assert source.charset=='utf-8'
        await send(a,{},401,'status')
        code=a
        a,b=[(await send(k,{},op='pair'))['token'] for k in (a,b)]
        await send(code,{},401,'pair')
        status=await send(a,{},op='status')
        assert status['account']=='1' and status['script']=='0.13.2' and '0.13.3' in status['compatible']
        await send('fake',{},401)
        await send(a,dict(rows=[ROW]*21),400)
        await send(a,dict(rows=[ROW],owner=2),400)
        await send(a,dict(rows=[dict(source='auction',name='Test',circulation=1)]),400)
        payload=dict(rows=[ROW,dict(ROW,uid=42),dict(ROW,name='Axe'),
                          dict(source='market',uid=UID+5,name=ROW['name'],price=500)])
        rows=(await send(a,payload))['rows']
        assert all(r['label']=='Identity conflict' for r in rows[1:3]) and rows[3]['cached']==500 and 'ticket' not in rows[3]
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
        await send(b,{},op='logout')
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
    from test_sparse_sales import TARGET,sale
    from utils.sparse_sales import describe
    from utils.valuation import Policy
    if not os.getenv('MARKET_BROWSER_TEST'):
        pytest.skip('Optional Chrome workflow')
    panels=[overlay.panel(dict(X,price=900),dict(source='auction',price=1000),
                          dict(evidence=ev),{},NOW) for ev in
            (EV,dict(EV,supported=False,net=None,confidence='Low',restriction='Low',rationale=[]))]
    from utils.manual_research import manual
    panels[1].update(fair=None,prediction=manual(TARGET,{},1798306500,True))
    panels[1]['research']=describe(TARGET,[sale()],[],NOW,Policy())
    subprocess.run(['node.exe','tests/overlay-browser.cjs'],timeout=90,check=True,
                   env=dict(os.environ,MI_FIXTURE=json.dumps(panels)))


def test_guidance_separate_from_eligibility():
    row=dict(source='auction',price=140_000_000)
    weak=dict(EV,supported=False,net=None,confidence='Low',liquidity='Thin',restriction='Low',rationale=[])
    manual=overlay.panel(X,row,dict(evidence=weak),{},NOW)
    assert manual['manual_max']==93_204_347 and manual['ceiling'] is None
    assert not manual['resale'] and manual['tone']=='amber'
    for x in [dict(X,stamp=NOW-1900),dict(X,bonuses=[]),dict(X,conflict=True)]:
        assert 'manual_max' not in overlay.panel(x,row,dict(evidence=weak),{},NOW)
    above=overlay.panel(X,row,dict(evidence=EV),{},NOW)
    assert above['label']=='Above supported ceiling' and above['ceiling']==100_000_000
    missing=overlay.panel(X,dict(source='auction'),dict(evidence=EV),{},NOW)
    assert missing['ceiling']==above['ceiling'] and not missing['resale'] and missing['profit'] is None
    settings=dict(strategy=dict(owned=[],targets=[dict(model=X['name'],maximum=350_000_000)]))
    both=overlay.panel(X,row,dict(evidence=dict(EV,net=500_000_000)),settings,NOW)
    assert both['binding'] and both['ceiling']==200_000_000 and both['personal_max']==350_000_000


def test_personal_budget_needs_confirmed_equipment_match():
    row=dict(source='auction',price=400_000_000)
    def check(settings):
        return overlay.panel(X,row,dict(evidence=EV),settings,NOW)
    assert check(dict(budget=500_000_000))['personal_max'] is None
    rule=dict(priority=2,slot='primary',maximum=350_000_000)
    settings=dict(rules={X['name'].casefold():rule})
    out=check(settings)
    assert out['personal_match'] and out['personal_max']==350_000_000
    rule.update(required='not on this item')
    assert check(settings)['personal_max'] is None


def test_manual_range_requires_relevant_peers():
    from utils.bid_guidance import peers
    r=dict(rarity='yellow',complete=True,damage=40,accuracy=50,bonuses=[dict(title='Focus',value=3)])
    sales=[dict(rarity='yellow',uid=i+1,price=50_000_000+i,damage=44,accuracy=49,
                names=['focus'],vals=[3],ended=NOW-1000) for i in range(5)]
    assert peers(sales,r,NOW,5)['peer_count']==5
    for change in [dict(complete=False),dict(bonuses=[]),dict(rarity='red'),dict(damage=33)]:
        assert not peers(sales,dict(r,**change),NOW,5)
    assert not peers([dict(x,names=['focus','bleed'],vals=[3,12]) for x in sales],r,NOW,5)


def test_persistent_devices(tmp_path,monkeypatch):
    from utils.overlay_devices import Devices,digest
    monkeypatch.setenv('OVERLAY_DEVICE_DAYS','30')
    d=Devices()
    d.path=tmp_path/'devices.json'
    def pair():
        code=d.issue(12)
        device,key=d.authorize(digest(code),True)
        assert code not in d.path.read_text() and key not in d.path.read_text()
        return device,digest(key)
    first,k1=pair()
    second,k2=pair()
    restart=Devices()
    restart.path=d.path
    assert len(restart.devices(12))==2
    assert not restart.revoke(13,first['device'])
    assert restart.revoke(12,first['device'])
    assert restart.authorize(k1)[1]=='revoked'
    with patch('utils.overlay_devices.time.time',return_value=NOW+2*86400):
        assert restart.authorize(k2)[0]['expires']>second['expires']
    with patch('utils.overlay_devices.time.time',return_value=NOW+34*86400):
        assert restart.authorize(k2)[1]=='expired'


def test_attribute_conflicts():
    from utils.overlay_match import match
    x=dict(X,damage=40,accuracy=60)
    r=dict(source='auction',name=x['name'],price=91_000_000,damage=40,accuracy=60,ends=x['ends'])
    assert match(r,[x])[1]=='Observation match'
    assert match(r,[x,dict(x,identity=23)])[1]=='Ambiguous'
    assert match(dict(r,auction=1,damage=42),[x])[1]=='Identity conflict'
    assert not match(dict(source='auction',name=x['name'],price=x['price']),[x])[0]


@isolated
async def test_unmonitored_research(c,another):
    await setup(c)
    await c.execute("""INSERT INTO auction_facts(id,ended,item_id,name,category,rarity,
        price,bids,damage,accuracy,quality,sold)
        SELECT i,$1::bigint-i*100,456,'Example','Weapon','yellow',90000000,3,46,69,116,true
        FROM generate_series(1,40) i""",NOW)
    await c.execute("INSERT INTO auction_bonus SELECT id,1,'Focus',3 FROM auction_facts")
    r=dict(source='auction',name='Example',damage=46,accuracy=69,quality=116,rarity='yellow',complete=True,
           bonuses=[dict(title='Focus',value=3)])
    results=await overlay.batch(c,1,[r,dict(r,source='market'),dict(r,name='Unknown'),
                                      dict(source='auction',name='Example')],NOW)
    for x in results[:2]:
        assert x['fair']==90000000 and 'ticket' not in x and x['level']==2
    assert results[2]['label']=='Model unresolved'
    assert results[3]['level']==5


@isolated
async def test_progressive_examples(c,another):
    await setup(c)
    examples=[('Thompson',487,45.07,47.56,'Powerful',19,23600001),
              ('Claymore Sword',217,65.62,52.32,'Bleed',25,50000001),
              ('Enfield SA-80',219,71.33,61.13,'Focus',17,73600001),
              ('Glock 17',12,33.44,57.73,'Motivation',18,28000001)]
    rows=[]
    for name,item,d,a,b,v,p in examples:
        await c.execute("""INSERT INTO auction_facts(id,ended,item_id,name,category,rarity,
            price,bids,damage,accuracy,sold)
            SELECT i+$2::bigint*100,$1::bigint-i*100,$2,$3,'Weapon','yellow',
                90000000,3,$4,$5,true FROM generate_series(1,12) i""",NOW,item,name,d,a)
        await c.execute('INSERT INTO auction_bonus SELECT id,1,$2,$3 FROM auction_facts WHERE item_id=$1',item,b,v)
        r=dict(source='auction',name=name+' (Common 256353)',price=p,damage=d,accuracy=a,
               bonuses=[dict(title=b,value=v)])
        rows.extend([dict(r,complete=True,rarity='yellow',auction=999999),r,
                     dict(r,bonuses=[dict(title=b,value=None)]),dict(source='auction',name=name)])
    with patch.object(overlay.db,'evaluate',wraps=overlay.db.evaluate) as evaluate:
        results=await overlay.batch(c,1,rows,NOW)
        assert evaluate.await_count==4
    assert [x['level'] for x in results]==[2,3,4,5]*4
    for x in results:
        assert 'ticket' not in x and not x.get('resale')
        if x['level']>2:
            assert x['range']==[90000000]*2 and not x.get('fair') and not x.get('ceiling')
    partial=dict(rows[1],rarity='yellow')
    await c.execute("INSERT INTO auction_bonus SELECT id,2,'Focus',3 FROM auction_facts WHERE item_id=487")
    out=await overlay.batch(c,1,[partial,dict(partial,item_id=12)],NOW)
    assert out[0]['level']==3 and 'confirmed bonus list' in out[0]['missing']
    assert out[1]['label']=='Model unresolved'


@isolated
async def test_range_guidance_and_coverage(c,another):
    from utils import active_index
    from tools.auction_coverage import measure
    from utils.market_source import remember_seller
    await setup(c)
    await c.execute("""INSERT INTO auction_facts(id,ended,item_id,name,category,rarity,
        price,bids,damage,accuracy,uid,sold)
        SELECT i,$1::bigint-i*100,23,'Benelli M1 Tactical','Weapon','yellow',
               50000000+i*1000000,3,50,69,i,true FROM generate_series(1,10) i""",NOW)
    await c.execute("INSERT INTO auction_bonus SELECT id,1,'Focus',3 FROM auction_facts")
    x=dict(X,id=800,identity=800,stamp=NOW,item_id=23,damage=46,accuracy=69,
           category='Weapon',rarity='yellow',bonuses=[dict(title='Focus',value=3)])
    index=active_index.Index()
    index.publish(NOW,{800:x})
    remember_seller(dict(id=800,seller=dict(name='Seller')),NOW)
    with patch.object(overlay,'active',index):
        out=(await overlay.batch(c,1,[dict(ROW,auction=800)],NOW))[0]
        assert out['manual_range'][0]<out['manual_range'][1] and out['peer_count']==10
        assert not out['fair'] and out['ceiling'] is None and not out['resale']
    async with c.transaction(readonly=True):
        counts,groups,_=await measure(c,index,NOW)
    assert groups['Focus']['interval']==counts['ranked']==1 and not counts['supported']
