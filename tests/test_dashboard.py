import asyncio
from aiohttp.test_utils import TestClient, TestServer
from utils.dashboard import Dashboard, COOKIE, start
from utils.dashboard_views import page, VIEWS
from test_auction_database import cluster, isolated
from test_auction_watch import Pool
from test_trading_ledger import setup, BUY, NOW
from utils import trading_ledger as ledger


def test_closed(monkeypatch):
    monkeypatch.setenv('RAILWAY_PUBLIC_DOMAIN','bad.example.com')
    monkeypatch.setenv('DASHBOARD_HOST','bad.example.com')
    assert asyncio.run(start(None)) is None


@isolated
async def test_views(c,another):
    await setup(c)
    await ledger.change(c,1,'buy',None,dict(BUY,name='<foo>'),NOW)
    for view in VIEWS:
        html = await page(c,2,'secret',dict(view=view))
        assert 'foo' not in html
        assert '<progress hidden' in html and 'Browse sections' in html
    own = await page(c,1,'secret',dict(view='Ledger'))
    assert 'foo&gt;' in own and '<foo>' not in own


@isolated
async def test_session(c,another):
    await setup(c)
    await ledger.change(c,2,'buy',None,BUY,NOW)
    domain = 'test.up.railway.app'
    service = Dashboard(Pool(c),domain)
    service.ready=True
    headers = {'Host':domain,'X-Forwarded-Proto':'https','Origin':'https://'+domain}
    async with TestClient(TestServer(service.app)) as client:
        assert (await client.get('/')).status==403
        assert 'Axe' not in await (await client.get('/',headers=headers)).text()
        code = service.issue(1)
        async def send(**fields):
            return await client.post('/',headers=headers,data=fields,allow_redirects=False)
        reply = await send(code=code)
        assert reply.status==303 and 'no-store' in reply.headers['Cache-Control']
        cookie = reply.cookies[COOKIE]
        assert cookie['secure'] and cookie['httponly'] and cookie['samesite']=='Strict'
        assert (await send(code=code)).status==403
        headers['Cookie']=COOKIE+'='+cookie.value
        assert (await send(view='Ledger')).status==403
        csrf = service.sessions[cookie.value][2]
        fields = dict(view='Ledger',csrf=csrf,owner='2')
        reply = await send(**fields)
        assert reply.status==200 and 'Axe' not in await reply.text()
        headers['Origin']='https://other.invalid'
        assert (await send(**fields)).status==403
        headers['Origin']='https://'+domain
        assert (await send(view='logout',csrf=csrf)).status==303
        assert (await send(**fields)).status==403


@isolated
async def test_actions(c,another):
    from utils.dashboard_actions import change
    from utils.opportunity_store import profile
    from utils.auction_watch import watches,save
    from test_auction_watch import gear
    import pytest
    await setup(c)
    values = dict(action='buy',view='Ledger',name='Bow',uid='999',source='market',
                  category='primary',purpose='resale',price='300',confirm='yes')
    await change(c,2,values,NOW)
    position = (await ledger.positions(c,2))[0]['id']
    sale = dict(view='Ledger',action='sell',confirm='yes',position=str(position),price='400',source='market')
    with pytest.raises(ValueError):
        await change(c,1,sale,NOW)
    with pytest.raises(ValueError):
        await change(c,2,dict(sale,confirm=''),NOW)
    await change(c,2,sale,NOW)
    assert await c.fetchval('SELECT count(*) FROM trade_revision WHERE position=$1',position)==2
    await change(c,2,dict(action='save',view='History',item='Bow'),NOW)
    await change(c,2,dict(action='allocate',view='Vanguard',percent='50',confirm='yes'),NOW)
    settings,_=await profile(c,2)
    assert settings['history_filter']==dict(item='Bow') and settings['goal_pct']==50
    assert (await profile(c,1))[0]=={}
    item = gear()
    stamp = item['ends']-1200
    await save(c,2,1,stamp,add=True,data=item,stamp=stamp)
    update=dict(view='Watches',auction='1',action='update',five='yes',confirm='yes')
    with pytest.raises(ValueError):
        await change(c,1,update,stamp)
    await change(c,2,update,stamp)
    assert (await watches(c,2))[0]['five']


@isolated
async def test_export_and_replay(c,another):
    await setup(c)
    await ledger.change(c,2,'buy',None,BUY,NOW)
    domain = 'test.up.railway.app'
    service = Dashboard(Pool(c),domain)
    service.ready=True
    headers = {'Host':domain,'X-Forwarded-Proto':'https','Origin':'https://'+domain}
    async with TestClient(TestServer(service.app)) as client:
        async def submit(**fields):
            return await client.post('/',headers=headers,data=fields,allow_redirects=False)
        out = await submit(code=service.issue(1,'Ledger'))
        key = out.cookies[COOKIE].value
        headers['Cookie']=COOKIE+'='+key
        csrf = service.sessions[key][2]
        assert 'Record manual' in await (await client.get('/',headers=headers)).text()
        out = await submit(view='Ledger',action='export',csrf=csrf,owner='2')
        assert out.content_type=='text/csv' and b'Axe' not in await out.read()
        data = dict(action='buy',view='Ledger',name='Bow',uid='999',source='market',
                    category='primary',purpose='resale',price='300',confirm='yes',csrf=csrf)
        out = await submit(**data)
        assert 'Recorded position' in await out.text()
        assert (await submit(**data)).status==403
        assert len(await ledger.positions(c,1))==1


def test_personal_ceiling():
    from utils.opportunity import resale_ceiling,policy
    assert resale_ceiling(policy(dict(available=2_000_000,cost=500)),300_000_000)==1_999_500
    assert resale_ceiling(policy(dict(available=0)),200_000_000)==0


@isolated
async def test_expired_code(c,another):
    service = Dashboard(Pool(c),'test.up.railway.app')
    code=service.issue(1)
    service.codes[code]=(1,0,'History')
    headers={'Host':service.domain,'X-Forwarded-Proto':'https','Origin':'https://'+service.domain}
    async with TestClient(TestServer(service.app)) as client:
        assert (await client.post('/',headers=headers,data=dict(code=code))).status==403
        assert not service.sessions


@isolated
async def test_locked_and_proxy(c,another):
    domain='test.up.railway.app'
    service=Dashboard(Pool(c),domain)
    headers={'Host':domain,'X-Forwarded-Proto':'https','Origin':'https://'+domain}
    async with TestClient(TestServer(service.app)) as client:
        assert (await client.get('/',headers=headers)).status==503
        service.ready=True
        for header in ('Host','X-Forwarded-Proto'):
            assert (await client.get('/',headers={**headers,header:'other'})).status==403
        data=[('code','one'),('code','two')]
        assert (await client.post('/',headers=headers,data=data)).status==400
        service.sessions['expired']=(1,0,'csrf','Overview')
        headers['Cookie']=COOKIE+'=expired'
        assert (await client.post('/',headers=headers,data=dict(action='export',csrf='csrf'))).status==403


@isolated
async def test_research_and_trades(c,another):
    from utils.dashboard_actions import change
    from test_live_market import refresh,auctions
    from utils.auction_watch import watches
    await setup(c)
    await refresh(c,auctions(),source='auction')
    await change(c,3,dict(view='Watches',action='watch',auction='1',confirm='yes'),int(__import__('time').time()))
    assert len(await watches(c,3))==1
    for view in ('Watches','Market'):
        assert 'Benelli' in await page(c,3,'token',dict(view=view))
    assert 'positive ID' in await page(c,3,'token',dict(view='Value',identifier='invalid'))
    assert 'No confirmed sales' in await page(c,3,'token',dict(view='History',item='missing'))

def test_discord_landing_with_coach_enabled(monkeypatch):
    import hashlib
    import json
    import secrets
    from types import SimpleNamespace
    from unittest.mock import AsyncMock
    from commands.dashboard import dashboard
    token=secrets.token_hex(32)
    monkeypatch.setenv('COACH_API_ENABLED','1')
    monkeypatch.setenv('COACH_PRIVATE_ENABLED','1')
    monkeypatch.setenv('COACH_BINDINGS',json.dumps({hashlib.sha256(token.encode()).hexdigest():'42'}))

    async def check():
        host='test.up.railway.app'
        origin='https://'+host
        headers={'Host':host,'X-Forwarded-Proto':'https'}
        service=Dashboard(None,host)
        assert service.integration.grants
        async with TestClient(TestServer(service.app)) as client:
            assert (await client.get('/login',headers=headers)).status==503
            service.ready=True
            send=AsyncMock()
            interaction=SimpleNamespace(client=SimpleNamespace(dashboard=service),user=SimpleNamespace(id=7),
                                        response=SimpleNamespace(send_message=send))
            await dashboard.callback(interaction,'Ledger')
            message=send.call_args.args[0]
            assert f'<{origin}/login>' in message and send.call_args.kwargs['ephemeral']
            code=message.split(chr(96))[1]
            assert service.codes[code][0]==7
            for path in ('/','/login'):
                reply=await client.get(path,headers=headers)
                assert reply.status==200 and not reply.cookies
                body=await reply.text()
                assert 'name=code' in body and 'action="/"' in body and code not in body
                assert reply.headers['Referrer-Policy']=='same-origin'
                assert 'no-store' in reply.headers['Cache-Control']
                assert (await client.head(path,headers=headers)).status==200
                assert (await client.get(path+'?source=test',headers=headers)).status==403
            for h in ('Host','X-Forwarded-Proto'):
                assert (await client.get('/login',headers={**headers,h:'invalid'})).status==403
            assert (await client.post('/login',headers=headers,data={'code':code})).status==405
            async def redeem(site):
                return await client.post('/',data={'code':code},headers={**headers,'Origin':site},allow_redirects=False)
            assert (await redeem('null')).status==403
            assert (await redeem('https://other.example')).status==403
            response=await redeem(origin)
            assert response.status==303
            key=response.cookies[COOKIE].value
            assert service.sessions[key][0]==7 and service.sessions[key][3]=='Ledger'
            assert (await redeem(origin)).status==403
            browser={**headers,'Cookie':COOKIE+'='+key}
            assert 'name=code' in await (await client.get('/login',headers=browser)).text()
            api=await client.post('/integration/v1/equipment',json={},headers=browser)
            assert api.status==403
            assert (await client.get('/',headers={**headers,'Authorization':'Bearer '+token})).status==200
            assert len(service.sessions)==1
    asyncio.run(check())
