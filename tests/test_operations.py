import asyncio
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from test_auction_database import cluster, isolated
from test_auction_watch import prepare, gear, Pool
from test_live_market import market, NOW, UID, ROOT, init
from utils import auction_watch as watch, live_market as live, market_source as src
from utils.auction_outcomes import forward_review


def test_ranked_book_four_pages():
    pages=[market(total=4,uid=UID+i,link=ROOT+f'itemmarket?bonus=Any&offset={i+1}' if i<3 else None)
           for i in range(4)]
    pages[0]['itemmarket']['listings'][0]['item_details']['bonuses']=[dict(title='Focus',value=4)]
    def run():
        return asyncio.run(src.scan('market',23,'Any',AsyncMock(side_effect=pages),0,local_bonus='Warlord'))
    result=run()
    assert not result.error and result.pages==4
    assert list(result.rows)==[UID+1,UID+2,UID+3]
    pages[3]['itemmarket']['cache_timestamp']-=1
    assert run().error=='mixed publications'
    pages[2]['itemmarket']['listings'][0]['item_details']['bonuses']=None
    assert run().error=='unverified page'


@pytest.mark.parametrize('total',[2,None])
def test_local_filter_needs_exact_total(total):
    fetch=AsyncMock(return_value=market(total=total or 1))
    fetch.return_value['_metadata']['total']=total
    result=asyncio.run(src.scan('market',23,'Any',fetch,0,local_bonus='Wither'))
    assert result.error and not result.rows


def test_boundary_retry_once():
    job=dict(source='auction',stamp=NOW)
    result=src.Scan(stamp=NOW,error=None,delay=900)
    assert live.publication_delay(job,result,NOW+1810)==75
    assert live.publication_delay(job,result,NOW+1885)>800
    result.error='partial'
    assert live.publication_delay(job,result,NOW+1810)==900
    assert live.worker_pause(job,SimpleNamespace(calls=[]))==10
    assert live.worker_pause(job,SimpleNamespace(calls=[time.monotonic()]*18))==16


def test_background_only(monkeypatch):
    monkeypatch.setattr(src,'get_api_key',lambda purpose:'fixture')
    monkeypatch.setattr(src,'_heads',src.OrderedDict())
    monkeypatch.setattr(src,'get_json',AsyncMock(return_value=market(stamp=NOW-4000)))
    async def run():
        for age in (0,40,80):
            monkeypatch.setattr(src.time,'time',lambda:NOW+age)
            await src.fetch_page('market',23,scheduled=True)
        assert src.get_json.await_count==2
        await src.fetch_page('market',23)
        assert src.get_json.await_count==3
    asyncio.run(run())
    assert src.background_expiry(NOW,NOW-7190,3600,True)==NOW
    assert src.background_expiry(NOW,NOW-4200,3600,False)==NOW


def test_forward_cutoff_and_identity():
    z=dict(stamp=NOW-60,at=NOW,ends=NOW+600,uid=10,item=1,fair=120,stage='ineligible')
    sale=dict(ended=NOW+610,uid=10,item_id=1,price=100,sold=True)
    groups={1:[dict(z,at=NOW+300,fair=180),z],2:[dict(z,uid=20)],3:[dict(z,at=NOW+610)],
            4:[dict(z,stage='unknown')],5:[dict(z,stamp=NOW-1801)]}
    text=forward_review(groups,dict.fromkeys(groups,sale),NOW+700)
    assert '3 verified closes' in text and '1 priced' in text
    assert 'signed +20.0%' in text
    assert '0 verified closes' in forward_review(groups,dict.fromkeys(groups,sale),NOW)


@isolated
async def test_recovery_claim_once(c,another):
    await init(c)
    await live.configure(c,23,2,'Warlord')
    await c.execute("UPDATE market_scan SET due=now()+interval '1 hour',attempted=now()-interval '15 minutes',error='terminal total mismatch'")
    job=await live.claim(c)
    assert job['source']=='market'
    assert not await live.claim(c)
    assert await live.publish(c,job,src.Scan(error='ranked total mismatch'))
    assert not await live.claim(c)


@isolated
async def test_missing_refresh_retry_does_not_block_reminder(c,another):
    await prepare(c)
    await watch.save(c,10,1,NOW,add=True,data=gear(1,1810),five=True)
    with pytest.MonkeyPatch.context() as m:
        lookup=AsyncMock(return_value=None)
        m.setattr(watch,'lookup',lookup)
        await watch.refresh_one(Pool(c),NOW+900)
        w=(await watch.watches(c,10))[0]
        assert w['refresh']==NOW+1020 and w['missing']
        assert (await watch.claim(c,NOW+910))[0][1]==['15 min']
        await watch.refresh_one(Pool(c),NOW+1020)
        await watch.refresh_one(Pool(c),NOW+1140)
        assert lookup.await_count==2
        assert not await watch.observe(c,w,gear(1,1700),NOW+1220,NOW+1220)
        assert (await watch.claim(c,NOW+1510))[0][1]==['5 min']


@isolated
async def test_weekly_owner_boundary(c,another):
    from utils import opportunity_store as db, opportunity_alerts as alerts
    await prepare(c)
    await db.migrate(c)
    await alerts.migrate(c)
    await c.execute("""
        INSERT INTO opportunity_alert(evaluation,owner_id,fingerprint,decided,outcome,result)
        SELECT i,0,'fixture',$1,'manual',
               '{"item":{"source":"market","identity":3}}'::jsonb
        FROM generate_series(1,5010) AS i
    """,NOW-200)
    await c.execute("""
        INSERT INTO opportunity_alert(evaluation,owner_id,fingerprint,decided,outcome,result)
        SELECT 6000+i,0,'fixture',$1,'would send',
            jsonb_build_object('item',jsonb_build_object('source','auction','identity',i,'ends',$1::bigint+i*900))
        FROM generate_series(1,2) AS i
    """,NOW)
    assert '0 decisions' in await alerts.weekly(c,1,NOW)
    assert '0 decisions' in await alerts.weekly(c,0,NOW+604801)
    report=await alerts.weekly(c,0,NOW)
    assert '5,012 decisions' in report and '1 actionable' in report
    assert 'market · 1 distinct listings · 1 manual' in report


def test_delayed_hourly_publication():
    job=dict(source='market',stamp=NOW)
    result=src.Scan(stamp=NOW,error=None,delay=3600)
    assert live.publication_delay(job,result,NOW+7201)==75
    assert live.publication_delay(job,result,NOW+7280)==300
    assert live.publication_delay(job,result,NOW+7580)==900
    assert live.publication_delay(job,result,NOW+8480)>2000
    result.error='mixed publications'
    assert live.publication_delay(job,result,NOW+7280)==3600
