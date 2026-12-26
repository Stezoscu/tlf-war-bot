import time
from types import SimpleNamespace
from unittest.mock import AsyncMock,patch

import pytest
from commands.auction_search import Pick
from utils import auction_search as s
from utils.auction_watch import watches
from utils.dashboard_views import page
from utils.dashboard_actions import change
from test_auction_database import cluster,isolated
from test_trading_ledger import setup
from test_auction_watch import Pool
from test_live_market import auctions,UID


def sample():
    d=auctions(stamp=int(time.time()))
    row=d['auctionhouse'][0]
    row.update(seller=dict(name='Seller'),timestamp=int(time.time())+1800)
    return d


@pytest.mark.parametrize('fields',[dict(seller='seller'),dict(item='Benelli'),dict(bonus='Warlord',percentage='15%'),
                                    dict(uid=str(UID)),dict(auction='#1')])
def test_search_fields(fields):
    entry=sample()['auctionhouse'][0]
    row=s.equipment('auction',23,entry,None)
    assert 'seller' not in row
    row['seller']='Seller'
    assert s.matches(row,s.parse(fields),int(time.time()))
    assert not s.matches(row,s.parse(fields),row['ends'])
    assert not s.matches(row,s.parse(dict(bonus='Warlord',percentage='10')),0)


@pytest.mark.parametrize('fields',[{},dict(percentage='1'),dict(auction='1,233 in circulation'),dict(bonus='x',percentage='nan')])
def test_bad_input(fields):
    with pytest.raises(ValueError):
        s.parse(fields)


@isolated
async def test_search_and_register(c,another):
    await setup(c)
    pool=Pool(c)
    with patch.object(s,'CACHE',{}),patch.object(s,'CHOICES',{}),patch.object(s,'REQUESTS',s.deque()),patch.object(
            s,'retrieve',AsyncMock(return_value=sample())) as fetch:
        message,options=await s.search(pool,1,dict(seller='seller'))
        assert len(options)==1 and 'partial' in message
        menu=Pick(1,options,None)
        assert 'Seller' in menu.menu.options[0].label
        key=next(iter(options))
        form=dict(view='Watches',action='pick',choice=key,maximum='500',confirm='yes')
        with pytest.raises(ValueError):
            await change(c,2,form,int(time.time()))
        html=await page(c,1,'token',dict(view='Watches',results=(message,options)))
        assert 'Watch this auction' in html
        await change(c,1,form,int(time.time()))
        assert (await watches(c,1))[0]['maximum']==500
        assert 'seller' not in (await watches(c,1))[0]['data']
        assert not await watches(c,2)
        s.CHOICES[1]=(0,options)
        with pytest.raises(ValueError):
            await s.register(c,1,key)
        await s.search(pool,2,dict(uid=str(UID)))
        assert fetch.await_count==1
        user=SimpleNamespace(id=1,send=AsyncMock())
        with patch.object(s,'TESTED',{}):
            assert 'accepted' in await s.test_dm(user)
            assert 'Wait' in await s.test_dm(user)
            user.id=2
            user.send.side_effect=TimeoutError
            assert 'unconfirmed' in await s.test_dm(user)


@isolated
async def test_bounded_pages(c,another):
    now=int(time.time())
    def reply(n):
        d=sample()
        d['auctionhouse'][0].update(id=n,timestamp=now+n)
        d['_metadata']['links']['next']=s.BASE+f'auctionhouse?cat=ongoing&from={now+n}'
        return d
    with patch.object(s,'CACHE',{}),patch.object(s,'REQUESTS',s.deque()),patch.object(
            s,'retrieve',AsyncMock(side_effect=[reply(i) for i in range(1,5)])) as fetch:
        assert len(await s.remote(None,None))==3
        assert fetch.await_count==3
        assert len(await s.remote(23,None))==1
        assert fetch.await_count==4


def test_command_registration():
    from commands.auctions import COMMANDS as historical
    from commands.market import COMMANDS as market
    from commands.opportunities import COMMANDS as opportunities
    from commands.auction_watch import auctionwatch
    from commands.auction_search import findauction,remindertest
    names=[x.name for x in (*historical,*market,*opportunities,auctionwatch,findauction,remindertest)]
    assert len(names)==len(set(names))
    assert {'auctionsearch','findauction','remindertest'}<=set(names)


def test_startup_registration_offline(monkeypatch):
    import asyncio
    import tfl_war_bot as bot
    class StopBeforeSync(Exception):
        pass
    async def check(*,guild):
        commands=bot.bot.tree.get_commands(guild=guild)
        names={command.to_dict(bot.bot.tree)['name'] for command in commands}
        assert {'auctionsearch','findauction','remindertest','dashboard','today','marketoverlay'}<=names
        assert len(names)==len(commands)
        raise StopBeforeSync
    monkeypatch.setattr(bot.bot.tree,'sync',check)
    with pytest.raises(StopBeforeSync):
        asyncio.run(bot.on_ready())
