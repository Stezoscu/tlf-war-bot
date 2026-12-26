import time
from utils.daily import brief,shortlist,goals
from utils.opportunity import preset,assess
from utils.dashboard_views import page
from utils import trading_ledger as ledger,auction_watch
from test_auction_database import cluster,isolated
from test_trading_ledger import setup,BUY,NOW,SALE
from test_auction_watch import gear
from test_opportunity import X,EV


def test_prices():
    now=X['stamp']
    auction=dict(X,source='auction',ends=now+1800)
    assert 'early watch 0' in shortlist([assess(auction,EV,{},now)],now)
    items=[X,dict(auction,price=90_000_000)]
    text=shortlist([assess(x,EV,{},now) for x in items],now)
    assert 'early watch 1' in text and 'immediate ask 1' in text
    assert 'bid $' in text and 'ask $' in text and 'Bids may rise' in text


def test_partial_targets():
    s=preset()
    s['goal_pct']=50
    assert 'need prices' in goals(s,[],200)
    for r in s['rules'].values():
        r['target']=500
    assert 'gap T$2,400' in goals(s,[],200)
    assert 'gap T$2,500' in goals(s,[],-200)


@isolated
async def test_slow_history_preserves_today(c,another):
    from unittest.mock import patch, AsyncMock
    await setup(c)
    async with c.transaction(readonly=True):
        for path,expected in [('utils.daily.db.alerts.weekly','Weekly summary timed out'),
                              ('utils.daily.auction_outcomes.review','Auction review timed out')]:
            with patch(path,AsyncMock(side_effect=TimeoutError)):
                result=str(await brief(c,1,int(time.time())))
            assert expected in result and 'Recorded resale capital' in result
            assert result.count('timed out')==1
            assert await c.fetchval('SELECT true')


@isolated
async def test_daily_privacy(c,another):
    await setup(c)
    key=await ledger.change(c,1,'buy',None,BUY,NOW)
    data=gear()
    now=int(time.time())
    await auction_watch.save(c,1,1,now,add=True,data=data,stamp=now,maximum=999,bid=True,committed=200)
    text=str(await brief(c,1,now))
    assert 'Axe' in text and 'committed 200' in text and 'no reliable mark' in text
    assert 'Axe' not in str(await brief(c,2,now))
    await ledger.change(c,1,'sell',key,SALE,NOW,True)
    html=await page(c,1,'csrf',dict(view='Today'))
    assert '15,000,000' in html and '0 open' in html
    assert '15,000,000' not in await page(c,2,'csrf',dict(view='Today'))
    assert 'Silent monitoring' in html and 'API roll=' in html


@isolated
async def test_aggregate_allowlist(c,another):
    from utils.auction_outcomes import review
    await setup(c)
    m=await review(c,0,NOW,aggregate=True)
    assert set(m)==set('early near confirmed pending unknown below plus5 plus10 closes priced within20 median_absolute median_signed'.split())
    assert m['median_absolute'] is None and m['priced']==0
