import asyncio
import json
import time
from unittest.mock import AsyncMock, MagicMock

import pytest

from commands.market import watch_lines
from test_auction_database import cluster, isolated
from test_auction_watch import prepare
from test_live_market import market, auctions, refresh
from test_opportunity import X, EV
from utils import opportunity_store as db, opportunity_alerts as alerts
from utils.api import TornClient, live_scan
from utils.live_market import next_delay
from utils.opportunity import assess, issues

NOW=1797930085


def test_reconstruct_first_rejections():
    for source,stamp,age in [('auction',1797928022,2063),('market',1797922682,7403)]:
        x=dict(X,source=source,stamp=stamp,ends=NOW+100)
        assert age==NOW-stamp
        assert issues(x,NOW)==['stale '+source]
    assert next_delay('market',1797922682,3600,1797922682+7165,True)==45


@pytest.mark.parametrize('feed,period',[('auction',900),('market',3600)])
def test_cache_clock(feed,period):
    stamp=NOW-2*period
    x=dict(X,source=feed,stamp=stamp,ends=NOW+10)
    assert not issues(x,NOW)
    assert issues(x,NOW+1)==['stale '+feed]
    assert next_delay(feed,stamp,None,NOW,True)==period
    assert next_delay(feed,stamp,None,NOW-90,True)==95
    assert next_delay(feed,stamp,None,NOW-90,False)==period
    assert next_delay(feed,None,None,NOW,False)==period
    assert next_delay(feed,stamp,period*3,NOW,True)>=period


def test_distinct_problems():
    x=dict(X,stamp=NOW+1,error=True,conflict=True)
    assert len(issues(x,NOW))==3
    assert assess(x,EV,{},NOW)['kind']=='ineligible'


def test_budget_telemetry():
    async def run():
        client=TornClient()
        client.session=MagicMock(closed=False)
        response=MagicMock(status=200)
        response.json=AsyncMock(return_value={})
        client.session.get.return_value.__aenter__.return_value=response
        for feed in ('auctionhouse','itemmarket','auctionhouselisting','pointsmarket'):
            await client.get('https://api.torn.com/v2/market/'+feed+'?key=never_report')
        token=live_scan.set(True)
        try:
            for feed in ('auctionhouse','itemmarket'):
                await client.get('https://api.torn.com/v2/market/23/'+feed+'?key=never_report')
        finally:
            live_scan.reset(token)
        assert len(client.attempts)==6 and set(client.attempts.values())=={1}
        text=client.usage()
        assert 'never_report' not in text and 'free=24' in text and 'peak=6' in text
    asyncio.run(run())


@isolated
async def test_rechecks_and_transitions(c,another):
    await prepare(c)
    await db.migrate(c)
    await alerts.migrate(c)
    x=dict(X,stamp=NOW)
    d=assess(x,dict(EV,supported=False,restriction='requires High confidence',rationale=[]),{},NOW)
    items={('market',1):x}
    await db.record(c,0,0,d)
    await alerts.plan(c,0,0,{},items,NOW)
    d['evaluated']=NOW+7210
    await db.record(c,0,0,d)
    await alerts.plan(c,0,0,{},items,NOW+7210)
    row=await c.fetchrow("""SELECT a.*, (o.result->>'rechecks')::bigint AS rechecks
        FROM opportunity_alert a JOIN opportunity o ON o.id=a.evaluation""")
    assert row['rechecks']==1
    assert json.loads(row['result'])['first_decision']['outcome']=='ineligible'
    assert 'stale market 1' in alerts.report([row])
    assert '1 additional' in alerts.report([row])


def test_repeat_price_counts():
    rows=[dict(result=json.dumps(assess(dict(X,stamp=NOW-i),EV,{},NOW)),
               decided=NOW,outcome='duplicate') for i in range(3)]
    text=alerts.report(rows)
    for term in ['1 UIDs','1 source listings','2 repeat snapshots','2 repeated prices']:
        assert term in text


@isolated
async def test_coverage(c,another):
    await prepare(c)
    await refresh(c,market(stamp=int(time.time())))
    await refresh(c,auctions(stamp=int(time.time())-2000),source='auction')
    lines=await watch_lines(c,1)
    assert '#23' in lines[1] and 'stale' in lines[1] and 'market' in lines[1]
