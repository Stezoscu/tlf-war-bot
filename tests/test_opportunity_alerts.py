from unittest.mock import AsyncMock

import pytest
from commands.opportunity_alerts import opportunityalerts,example
from test_auction_database import cluster,isolated
from test_auction_watch import prepare,Pool
from test_opportunity import X,EV,NOW
from utils.opportunity import assess
from utils import opportunity_store as db, opportunity_alerts as a


def test_thresholds():
    d=assess(X,EV,{},NOW)
    p=a.preferences({})
    assert a.decide(d,p,NOW)=='would send'
    assert a.decide(d,p,NOW,last=NOW-10)=='rate limited'
    assert a.decide(d,p,NOW+7300)=='stale or conflicting'
    assert a.decide(d,dict(p,resale=False),NOW)=='disabled'
    assert a.decide(d,dict(p,matches=20),NOW)=='threshold'
    assert a.decide(d,dict(p,maximum=10),NOW)=='preference'
    assert a.decide(d,dict(p,quiet_start=NOW//3600%24,quiet_end=(NOW//3600+1)%24),NOW)=='quiet'
    assert a.decide(d,p,NOW,d)=='duplicate'


@pytest.mark.parametrize('bad',[dict(profit=1),dict(minutes=0),dict(matches=9),dict(destination='guild'),
                                dict(quiet_end=15),dict(roi=10)])
def test_bad_prefs(bad):
    with pytest.raises(ValueError):
        a.preferences(bad)


@isolated
async def test_restart_and_delivery(c,another):
    await prepare(c)
    await db.migrate(c)
    await a.migrate(c)
    await a.migrate(c)
    await db.edit(c,1,lambda s:s.update(alerts={}))
    d=assess(X,EV,{},NOW)
    await db.record(c,1,1,d)
    items={('market',1):X}
    hits=await a.plan(c,1,1,{},items,NOW)
    assert len(hits)==1
    send=AsyncMock()
    await a.deliver(Pool(c),1,hits,send)
    send.assert_not_called()
    other=await another()
    try:
        assert not await a.plan(other,1,1,{},items,NOW+1)
        assert not await a.plan(other,2,1,{},items,NOW+1)
        y=dict(X,source='auction',price=99_000_000,ends=NOW+1600,stamp=NOW+901)
        items={('auction',1):y}
        await db.record(c,1,1,assess(y,EV,{},NOW+901))
        assert not await a.plan(other,1,1,{},items,NOW+901)
        y.update(price=90_000_000,stamp=NOW+902)
        await db.record(c,1,1,assess(y,EV,{},NOW+902))
        assert await a.plan(other,1,1,{},items,NOW+902)
        rows=await c.fetch('SELECT * FROM opportunity_alert')
        assert '2 would send' in a.report(rows) and 'duplicate' in a.report(rows)
        assert 'preview' in await example(c,rows)
        with pytest.MonkeyPatch.context() as m:
            m.setattr(a,'LIVE_APPROVED',True)
            send.side_effect=RuntimeError()
            await a.deliver(Pool(c),1,hits,send)
            assert await c.fetchval("SELECT count(*) FROM opportunity_alert WHERE delivery='failed'")==1
    finally:
        await other.close()
