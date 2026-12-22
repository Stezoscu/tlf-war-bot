import time
from aiohttp.test_utils import TestClient, TestServer
from utils.dashboard import Dashboard, COOKIE
from utils.dashboard_views import page, GROUPS, VIEWS
from utils.armour_evidence import ALTERNATIVES, describe, evidence, PIECES
from utils import opportunity_store as db
from test_auction_database import cluster, isolated
from test_trading_ledger import setup
from test_auction_watch import Pool


def test_sections():
    sections=[x for group in GROUPS.values() for x in group.split()]
    assert sorted(sections)==sorted(VIEWS)
    assert len({item for group in (PIECES,ALTERNATIVES) for pieces in group.values() for item,_ in pieces})==30


def test_distribution():
    rows=[dict(id=i,price=i*100,rarity='yellow',ended=i,bonuses=[dict(title='Test',value=i)]) for i in range(1,5)]
    q1,summary=describe(rows)
    assert q1==175 and '250' in summary and 'median 2.5' in summary
    assert describe(rows[:3])[0] is None


@isolated
async def test_armour_evidence(c,another):
    await setup(c)
    now=int(time.time())
    await c.executemany("""INSERT INTO auction_facts(id,item_id,name,price,ended,rarity,sold,bids,armour,quality)
                         VALUES($1,1359,'Vanguard Gloves',$2,$3,'yellow',true,3,55,110)""",
                         [(i,i*100,now-i) for i in range(1,7)])
    await c.execute("INSERT INTO auction_bonus SELECT id,1,'Test',15 FROM auction_facts")
    await db.edit(c,1,lambda s:s.update(budget=12345))
    lines=await evidence(c,1,'hands',now)
    assert '6 ranked sales' in lines[1] and '12345' in lines[1] and 'Test ×6' in lines[1]
    assert 'valuation confidence' in lines[1] and 'remaining' in lines[1]
    assert '12345' not in await page(c,2,'token',dict(view='Armour',slot='hands'))
    other=await page(c,1,'token',dict(view='Armour',slot='body',group='alternatives'))
    assert 'Dune Vest' in other and 'Vanguard Gloves' not in other
    assert (await db.profile(c,1))[0]==dict(budget=12345)


@isolated
async def test_session_policy(c,another):
    domain='test.up.railway.app'
    service=Dashboard(Pool(c),domain)
    service.ready=True
    headers={'Host':domain,'X-Forwarded-Proto':'https','Origin':'https://'+domain}
    async with TestClient(TestServer(service.app)) as client:
        for minutes,status in [('60',400),('0',400),('10',303),('20',303),('30',303)]:
            r=await client.post('/',headers=headers,data=dict(code=service.issue(1),minutes=minutes),allow_redirects=False)
            assert r.status==status
            if status==303:
                cookie=r.cookies[COOKIE]
                assert int(cookie['max-age'])==int(minutes)*60
                assert 0<service.sessions[cookie.value][1]-time.monotonic()<=int(minutes)*60
