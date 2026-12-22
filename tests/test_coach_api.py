import asyncio
import hashlib
import json
import os
import secrets
from pathlib import Path
from unittest.mock import patch

from aiohttp.test_utils import TestClient, TestServer
import pytest

from test_auction_database import cluster, isolated
from test_auction_watch import Pool, gear
from test_trading_ledger import setup, BUY, NOW
from test_valuation import prepare, UID
from utils import coach_api as api, opportunity_store as db, auction_watch, trading_ledger
from utils.dashboard import Dashboard
from utils.valuation_queries import resolve

DOMAIN = 'test.up.railway.app'
TOKENS = [secrets.token_hex(32) for _ in range(3)]
HEAD = {'Host':DOMAIN,'X-Forwarded-Proto':'https'}
CONTRACT = json.loads((Path(__file__).parents[1]/'docs/integration.openapi.json').read_text())


def test_contract():
    assert set(CONTRACT['paths'])=={'/'+op for op in api.PUBLIC | api.PRIVATE}
    for op in api.PRIVATE:
        assert CONTRACT['paths']['/'+op]['post']['tags']==['owner']


def server(c,private=True):
    grants = {hashlib.sha256(t.encode()).hexdigest():s for t,s in zip(TOKENS,['market','1','2'])}
    with patch.dict(os.environ,COACH_API_ENABLED='1',COACH_BINDINGS=json.dumps(grants),COACH_PRIVATE_ENABLED=str(int(private))):
        dashboard = Dashboard(Pool(c),DOMAIN)
    dashboard.ready = True
    return dashboard


async def post(client,op,token=1,fields=None,status=200,**headers):
    h = {**HEAD,'Authorization':'Bearer '+TOKENS[token],**headers}
    r = await client.post(api.PATH+op,json={} if fields is None else fields,headers=h)
    assert r.status==status,(op,r.status)
    assert 'no-store' in r.headers['Cache-Control']
    data = await r.json()
    if status==200:
        assert data['version']==1 and data['as_of']>0
        response = CONTRACT['paths']['/'+op]['post']['responses']['200']
        schema = response['content']['application/json']['schema']['properties']['data']
        assert set(data['data'])==set(schema['properties'])
        for row in data['data'].get('items',[]):
            assert set(row)==set(schema['properties']['items']['items']['properties'])
        return data['data']
    assert set(data)=={'error'}


def test_closed_and_authenticated():
    async def scenario():
        assert not server(None,False).integration.grants
        with patch.dict(os.environ,COACH_API_ENABLED='1',COACH_BINDINGS='invalid'):
            assert not api.bindings()
        dashboard = server(None)
        async with TestClient(TestServer(dashboard.app)) as client:
            dashboard.ready = False
            await post(client,'health',status=404)
            dashboard.ready = True
            await post(client,'health',Authorization='',status=401)
            await post(client,'health',Authorization='Bearer '+secrets.token_hex(32),status=401)
            await post(client,'health',Cookie='test',status=403)
            await post(client,'health',Origin='https://'+DOMAIN,status=403)
            await post(client,'health?owner=1',status=403)
            await post(client,'health',status=403,**{'X-Forwarded-Proto':'http'})
            for op in api.PRIVATE:
                await post(client,op,0,status=403)
            for f in ({'owner':2},{'discord_id':2},{'torn_id':2},{'page':76},{'page':True}):
                await post(client,'equipment',fields=f,status=400)
            r = await client.post(api.PATH+'equipment',data='{"page":1,"page":2}',
               headers={**HEAD,'Authorization':'Bearer '+TOKENS[1],'Content-Type':'application/json'})
            assert r.status==400
            dashboard.integration.grants.clear()
            await post(client,'health',status=404)
    asyncio.run(scenario())


def test_market_only_and_kill_switch():
    key = hashlib.sha256(TOKENS[0].encode()).hexdigest()
    with patch.dict(os.environ,COACH_API_ENABLED='1',COACH_PRIVATE_ENABLED='0',
                    COACH_BINDINGS=json.dumps({key:'market'})):
        assert api.bindings()=={key:None}
        with patch.dict(os.environ,COACH_API_ENABLED='0'):
            assert not api.bindings()
        with patch.dict(os.environ,COACH_BINDINGS=json.dumps({key:'1'})):
            assert not api.bindings()


def test_limits():
    async def scenario():
        dashboard = server(None)
        async with TestClient(TestServer(dashboard.app)) as client:
            for key in (0,1,2):
                for _ in range(6 if key==2 else 12):
                    await post(client,'conversion',key,status=400)
                await post(client,'conversion',key,status=429)
    asyncio.run(scenario())


@isolated
async def test_market_consistency(c,another):
    await prepare(c)
    expected = await resolve(c,'uid',str(UID))
    dashboard = server(c)
    original = api.report
    async def checked(conn,*args):
        assert await conn.fetchval('SHOW transaction_read_only')=='on'
        return await original(conn,*args)
    with patch.object(api,'report',checked):
        async with TestClient(TestServer(dashboard.app)) as client:
            uid = await post(client,'valuation',0,dict(uid=UID))
            assert uid['fair']==expected.value==300 and uid['confidence']==expected.assess().confidence
            assert uid['liquidity']==expected.assess().liquidity.label
            manual = dict(item_id=23,rarity='yellow',bonus='Focus',value=3,second='Warlord',
                          second_value=15,damage=46,accuracy=69)
            assert (await post(client,'valuation',0,manual))['fair']==300
            summary = await post(client,'comparables',0,manual)
            assert summary['matches']==500 and summary['median']==300 and 'items' not in summary
            prices = await post(client,'prices',0,dict(item_id=23))
            assert prices['ask']['lowest']==500
            await c.execute("UPDATE market_scan SET error='mixed publications' WHERE source='market'")
            rows = await post(client,'observations',0,dict(item_id=23))
            assert any(x['issues'] for x in rows['items'])
            assert (await post(client,'prices',0,dict(item_id=23)))['ask']['count']==0
            assert len((await post(client,'health',0))['feeds'])==2
            assert (await post(client,'conversion',0,dict(amount=100,dollars_per_pack=50)))['whole']==2


@isolated
async def test_private_scope(c,another):
    await setup(c)
    await trading_ledger.change(c,1,'buy',None,BUY,NOW)
    await auction_watch.save(c,1,44,NOW,add=True,data=gear(44),stamp=NOW,notes='SECRET')
    await db.edit(c,1,lambda x:x.update(owned={str(i):dict(name='Vanguard Gloves',slot='hands',
                equipped=i==0,uid=i+10) for i in range(21)},rules={'axe':dict(name='Axe',slot='melee',target=20)}))
    async with TestClient(TestServer(server(c).app)) as client:
        first = await post(client,'equipment')
        assert first['total']==21 and len(first['items'])==20 and first['items'][0]['equipped']
        assert len((await post(client,'equipment',fields={'page':2}))['items'])==1
        assert (await post(client,'targets'))['items'][0]['target']==20
        assert (await post(client,'vanguard'))['covered']==['hands']
        watch = await post(client,'watches')
        assert 'SECRET' not in str(watch) and watch['items'][0]['reminder_times']
        assert (await post(client,'capital'))['stock']==81000000
        portfolio = await post(client,'portfolio')
        assert portfolio['total']==1 and 'notes' not in str(portfolio)
        for op in api.PRIVATE:
            other = await post(client,op,2)
            assert not other.get('items') and not other.get('stock') and not other.get('covered')
