import asyncio
import json
import os
import re
import time
from pathlib import Path
from unittest.mock import patch, AsyncMock
import pytest
from aiohttp.test_utils import TestServer, TestClient
from test_auction_database import cluster, isolated
from test_auction_watch import gear, Pool
from test_live_market import refresh, auctions, market
from test_trading_ledger import setup
from test_coach_api import server, post
from utils import discovery as find, strategy, market_actions as actions, opportunity_store as db
from utils import auction_watch, marketplace
from utils.dashboard import Dashboard
from utils.dashboard_views import page

EXAMPLE=Path('docs/strategy.example.json').read_text()
NOW=int(time.time())


def test_plan():
    plan=strategy.proposed(strategy.EMPTY,EXAMPLE,'merge')
    assert not plan['owned'] and len(plan['targets'])==4
    assert strategy.proposed(plan,EXAMPLE,'merge')==plan
    assert strategy.proposed(plan,json.dumps(strategy.EMPTY),'replace')==strategy.EMPTY
    for bad in ['{"version":1,"version":1}',EXAMPLE.replace('respect','debuff'),
                EXAMPLE.replace('"priority": 3','"priority": true'),EXAMPLE.replace('"priority": 3','"minimum": NaN'),
                EXAMPLE.replace('"priority": 3','"maximum": -1')]:
        with pytest.raises(ValueError):
            strategy.proposed(plan,bad,'merge')


def test_free_research():
    rows=[]
    for i,name in enumerate(('SMG','Rifle')):
        x=dict(gear(),source='auction',identity=i,stamp=NOW,name=name,bonuses=[
            dict(title='Stricken',value=10+i),dict(title='Focus',value=2)])
        rows.append(find.analyse(x,{},dict(strategy=json.loads(EXAMPLE)),NOW))
    q=find.parse(dict(bonus='stricken',second='focus',minimum='10',sort='bonus',category='weapon'))
    assert all(find.accepts(r,q,NOW) and r['research'] and not r['personal'] and r['plans'] for r in rows)
    assert sorted(rows,key=lambda r:find.order(r,q))[0]['x']['name']=='Rifle'
    assert not find.accepts(rows[0],dict(q,minimum=11),NOW)
    assert not find.accepts(rows[0],dict(q,armour=10),NOW)
    assert not find.accepts(rows[0],dict(q,eligible='resale'),NOW)
    bazaar=find.analyse(dict(rows[0]['x'],source='bazaar',ends=None),{}, {},NOW)
    assert find.accepts(bazaar,dict(q,source='bazaar'),NOW)
    assert not actions.snapshot([bazaar],q,NOW)[0]
    assert 'Bazaar' in marketplace.card(1,'',bazaar,{}, {},NOW)
    for f in [dict(price='inf'),dict(minimum=5),dict(damage='nan'),dict(slot='bad')]:
        with pytest.raises(ValueError):
            find.parse(f)


@isolated
async def test_strategy_api(c,another):
    await setup(c)
    preview,_=await actions.run(c,1,dict(action='preview',document=EXAMPLE,mode='merge'),NOW)
    assert (await db.profile(c,1))[1]==0
    key=actions.ticket(1,'plan',(strategy.EMPTY,preview['preview']))
    f=dict(action='apply',ticket=key,confirm='yes')
    with pytest.raises(ValueError):
        await actions.run(c,2,f,NOW)
    async with c.transaction():
        await actions.run(c,1,f,NOW)
    with pytest.raises(ValueError):
        await actions.run(c,1,f,NOW)
    async with TestClient(TestServer(server(c).app)) as client:
        result=await post(client,'strategy')
        assert result['total']==4 and result['items'][0]['bonus']=='Stricken'
        assert not (await post(client,'strategy',2))['items']
        await post(client,'strategy',0,status=403)


@isolated
async def test_search_flow(c,another):
    await setup(c)
    await refresh(c,market())
    await refresh(c,auctions(),source='auction')
    html=await page(c,1,'token',dict(view='Find',bonus='Warlord'))
    assert '2 results' in html and 'Watch this auction' in html and 'partial' in html.lower()
    valuation=await page(c,5,'token',dict(view='Value',source='auction',identifier='1'))
    pick=re.search('Watch this auction.*?name="ticket" value="([^"]+)"',valuation,re.S)[1]
    async with c.transaction():
        await actions.run(c,5,dict(action='register',ticket=pick,confirm='yes',bid='yes',reported='previous bid'),NOW)
    assert 'previous bid' in (await auction_watch.watches(c,5))[0]['notes']
    today=await page(c,5,'t',dict(view='Today'))
    remove=re.search('Watched · update.*?name="ticket" value="([^"]+)"',today,re.S)[1]
    async with c.transaction():
        await actions.run(c,5,dict(action='unwatch',ticket=remove),NOW)
    assert not await auction_watch.watches(c,5)
    key=re.search('Watch this auction.*?name="ticket" value="([^"]+)"',html,re.S)[1]
    fields=dict(action='register',ticket=key,maximum='300',bid='yes',committed='100',five='yes',fifteen='yes')
    with pytest.raises(ValueError):
        await actions.run(c,1,fields,NOW)
    fields.update(confirm='yes')
    with pytest.raises(ValueError):
        await actions.run(c,2,fields,NOW)
    async with c.transaction():
        await actions.run(c,1,fields,NOW)
    w,=await auction_watch.watches(c,1)
    assert w['maximum']==300 and w['committed']==100 and w['five'] and w['fifteen']
    html=await page(c,1,'token',dict(view='Find',bonus='Warlord'))
    key=re.search('Watched · update.*?name="ticket" value="([^"]+)"',html,re.S)[1]
    async with c.transaction():
        await actions.run(c,1,dict(fields,ticket=key,action='amend',maximum='250'),NOW)
    assert (await auction_watch.watches(c,1))[0]['maximum']==250
    q=dict(bonus='Warlord',category='primary',sort='bid')
    async with c.transaction():
        await actions.run(c,1,dict(action='remember',ticket=actions.ticket(1,'query',q),title='War'),NOW)
    assert '2 matches' in await page(c,1,'t',dict(view='Saved'))
    async with c.transaction():
        await actions.run(c,1,dict(action='acknowledge',ticket=actions.ticket(1,'saved','War')),NOW)
    assert '0 changes' in await page(c,1,'t',dict(view='Saved'))
    assert 'War' not in await page(c,2,'t',dict(view='Saved'))
    await refresh(c,market(price=400,stamp=NOW+1))
    rows=await find.population(c,1,NOW+2)
    saved=(await db.profile(c,1))[0]['searches']['War']
    assert 'Down' in str((await actions.changes(c,saved,rows,NOW+2))[2])
    with patch.object(find,'history',AsyncMock(return_value=[dict(item_id=23)])),patch.object(
        find,'fetch_page',AsyncMock(return_value=market())) as fetch,patch.object(find.finder,'CACHE',{}),patch.object(
        find.finder,'REQUESTS',find.finder.deque()):
        for _ in range(2):
            assert await find.extend(Pool(c),dict(q,source='market'))
        assert fetch.await_count==1 and fetch.await_args.args[-1]=='Any'
    with patch.object(find,'history',AsyncMock(return_value=[dict(item_id=i) for i in (23,23,89,88)])),patch.object(
            find,'asks',AsyncMock(return_value=[])) as asks:
        await find.extend(Pool(c),dict(q,source='market'))
        assert [call.args[0] for call in asks.await_args_list]==[89,88]


@isolated
async def test_browser(c,another):
    if not os.getenv('MARKET_BROWSER_TEST'):
        pytest.skip('Optional Chrome workflow')
    await setup(c)
    await refresh(c,market())
    await refresh(c,auctions(),source='auction')
    service=Dashboard(Pool(c),'test.up.railway.app')
    service.ready=True
    async with TestServer(service.app) as srv:
        for width in (390,1440):
            process=await asyncio.create_subprocess_exec('node.exe','tests/market-browser.cjs',
                str(srv.port),str(width),service.issue(width,'Find'))
            assert await asyncio.wait_for(process.wait(),60)==0
            assert (await auction_watch.watches(c,width))[0]['maximum']==500


@isolated
async def test_history_research_and_aggregate_smoke(c,another):
    await setup(c)
    await c.execute("""INSERT INTO auction_facts(id,ended,item_id,name,category,price,sold,rarity,damage,accuracy,quality)
        SELECT i,$1::bigint-i,23,'Example','Primary',i*100,true,'yellow',45,65,110 FROM generate_series(1,10) AS i;
        """,NOW)
    await c.execute("""INSERT INTO auction_bonus SELECT i,1,'Stricken',CASE WHEN i>5 THEN 10 ELSE 15 END
        FROM generate_series(1,10) AS i""")
    rows=await find.history(c,dict(bonus='Stricken',category='weapon'),NOW)
    assert len(rows)==10 and 'n=5' in marketplace.research(rows,30)
    from utils.market_audit import audit
    await audit(c)


@isolated
async def test_publication_and_cap(c,another):
    await setup(c)
    await refresh(c,auctions(),source='auction')
    plan=json.loads(EXAMPLE)
    plan['budget']=500
    await db.edit(c,7,lambda s:s.update(strategy=plan))
    rows=await find.population(c,7,NOW)
    row=next(r for r in rows if r['x']['source']=='auction')
    assert row['personal'] and not row['resale']
    assert find.analyse(dict(row['x'],targeted=True),{},dict(strategy=plan),NOW)['research']
    assert find.analyse(dict(row['x'],error=True),{},dict(strategy=plan),NOW)['research']
    assert find.analyse(dict(row['x'],price=500),{},dict(strategy=plan),NOW)['research']
    q=dict(bonus='Warlord',category='weapon',price=1234)
    async with c.transaction():
        await actions.run(c,7,dict(action='remember',ticket=actions.ticket(7,'query',q),title='Goal'),NOW)
    f,_=await actions.run(c,7,dict(action='convert',ticket=actions.ticket(7,'saved','Goal')),NOW)
    assert f['preview']['targets'][-1]['maximum']==1234 and (await db.profile(c,7))[0]['strategy']==plan
