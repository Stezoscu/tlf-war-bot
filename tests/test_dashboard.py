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
    own = await page(c,1,'secret',dict(view='Ledger'))
    assert 'foo&gt;' in own and '<foo>' not in own


@isolated
async def test_session(c,another):
    await setup(c)
    await ledger.change(c,2,'buy',None,BUY,NOW)
    domain = 'test.up.railway.app'
    service = Dashboard(Pool(c),domain)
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
