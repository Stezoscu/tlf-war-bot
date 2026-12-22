import json
import pytest
from test_auction_database import cluster, isolated
from test_auction_watch import prepare
from test_opportunity import X, EV, NOW
from utils.opportunity import assess
from utils import opportunity_store as db, opportunity_alerts as alerts
from utils.auction_outcomes import stage, snapshot, outcome, review, examples


def auction(end=1200,price=70_000_000,now=NOW,**kwargs):
    x=dict(X,source='auction',ends=NOW+end,price=price)
    return assess(x,dict(EV,valued_at=now),kwargs,now)


def test_immediate_vs_shortlist():
    p=alerts.preferences({})
    assert alerts.decide(assess(X,EV,{},NOW),p,NOW)=='would send'
    assert alerts.decide(auction(),p,NOW)=='early watch'
    assert alerts.decide(auction(),p,NOW+300)=='awaiting check'
    assert alerts.decide(auction(now=NOW+300),p,NOW+300)=='would send'
    assert alerts.decide(auction(900),p,NOW+600)=='awaiting check'
    assert alerts.decide(auction(300),p,NOW+300)=='stale or conflicting'


def test_changed_end_and_boundaries():
    d=auction(901)
    x=d['item']
    old=(x,NOW,d['evidence'])
    assert db.batch({1:x},{1:old},{},NOW)==[]
    assert db.batch({1:x},{1:old},{},NOW+1)==[1]
    assert not db.reusable(old,x,NOW+1)
    assert stage(auction(900),NOW)=='near close'
    assert stage(auction(2400),NOW)=='early watch'
    assert stage(auction(300,100_000_000),NOW)=='no bid room'
    assert stage(auction(300,100_000_001),NOW)=='over ceiling'


def test_historical_early_is_not_actionable():
    row=dict(result=json.dumps(auction()),outcome='would send',decided=NOW)
    assert '0 would send' in alerts.report([row])


@pytest.mark.parametrize('change',[dict(uid=None),dict(uid=2),dict(item_id=3),dict(sold=False),
                                  dict(ended=NOW-1),dict(ended=NOW+2000)])
def test_unverified_outcome(change):
    sale=dict(uid=1,item_id=1,sold=True,price=50,ended=NOW+1200)
    sale.update(change)
    r=outcome([snapshot(auction())],sale,NOW+1300)
    assert 'close' not in r
    assert outcome([snapshot(auction())],None,NOW+1300)['status']=='unknown'


@isolated
async def test_private_close_and_check_history(c,another):
    await prepare(c)
    await db.migrate(c)
    await alerts.migrate(c)
    for d in [auction(),auction(now=NOW+300,price=80_000_000),auction(now=NOW+900,price=94_000_000)]:
        await db.record(c,10,1,d)
        await alerts.plan(c,10,1,{}, {('auction',1):d['item']},d['evaluated'])
    assert not await review(c,11,NOW+1500)
    assert (await review(c,10,NOW+1500))[1]['status']=='unknown'
    await c.execute("INSERT INTO auction_facts(id,uid,item_id,sold,price,ended) VALUES(1,1,1,true,95000000,$1)",NOW+1200)
    data=await review(c,10,NOW+1500)
    r=data[1]
    assert r['early'] and r['near'] and r['initial']==70_000_000
    assert r['last']['bid']==94_000_000 and r['profit']==20_000_000
    assert r['below'] and r['plus5'] and not r['plus10']
    assert '95,000,000' in examples(data,1)
    assert await c.fetchval("SELECT jsonb_array_length(result->'checks') FROM opportunity")==3
