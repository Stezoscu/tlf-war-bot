"""Reconstructed PDA rows over real authenticated loopback and disposable Postgres."""
import asyncio
import os
import time
from unittest.mock import patch, AsyncMock

import pytest
from aiohttp.test_utils import TestServer, TestClient
from test_auction_database import isolated,cluster
from test_auction_watch import Pool
from test_trading_ledger import setup
from utils import active_index,overlay,market_source,auction_watch
from utils.dashboard import Dashboard
from utils.manual_research import fitted
from utils.dashboard_views import page
from commands.auction_watch import listing

SAMPLE=[
    (483,'MP5k','Seller-One',50.99,59.42,80000001,164.02,'orange','Proficience',29,134),
    (485,'Skorpion','Seller-One',47.16,59.45,222222793,126.07,'yellow','Warlord',16,134),
    (241,'Bushmaster Carbon 15','Second',55.47,61.08,56392025,95.52,'yellow','Warlord',15,139),
    (483,'MP5k','Seller-One',50.57,58.42,70000001,149.87,'orange','Wither',32,134),
]


PAIRS=[
    (399,'ArmaLite M-15A4','Player220224',73.96,62.97,68637968,119.31,'yellow','Achilles',65,103),
    (399,'ArmaLite M-15A4','Player220224',75.76,62.78,351000001,135.43,'yellow','Powerful',16,104),
    (*SAMPLE[3][:-1],108),(*SAMPLE[0][:-1],108),
]


# 13:02:46 UTC publication. Shift the clock for local runs and alias both player roles.
ROLES=[
    (25,'P90','13Player',54.84,55.62,245000001,114.54,'yellow','Revitalize',11,1628),
    (237,'Kodachi','Second',75.69,66.95,2000000001,246.39,'red','Weaken',44,2764),
    (241,'Bushmaster Carbon 15','-TEST-PLAYER-',56.26,60.81,172000001,100.67,'yellow','Revitalize',10,3110),
    (241,'Bushmaster Carbon 15','Fourth',55.47,61.08,144454434,95.52,'yellow','Warlord',15,4800),
    (146,'Yasukuni Sword','-TEST-PLAYER-',70.55,54.94,80000001,114.87,'yellow','Bleed',21,3111),
]


@isolated
async def test_pda_roles(c,another):
    await delivery(c,ROLES)


@isolated
async def test_pda_pairs(c,another):
    await delivery(c,PAIRS)


@isolated
async def test_native_delivery(c,another):
    await delivery(c,SAMPLE)


async def delivery(c,sample):
    if not os.getenv('MARKET_BROWSER_TEST'):
        pytest.skip('Chrome required')
    await setup(c)
    service=Dashboard(Pool(c),'test.up.railway.app')
    service.ready=True
    now=int(time.time())
    stamp=now-1300
    index=active_index.Index()
    rows={}
    for i,(item,name,seller,d,a,price,q,r,title,value,minutes) in enumerate(sample,500):
        offset=minutes*60
        seller_id=123
        if sample is ROLES:
            j=i-500
            offset=minutes
            i=[607246,607249,607252,607265,607253][j]
            seller_id=102 if j==4 else 100+j
            if os.getenv('MI_EXAMPLES'):
                import json
                seller=json.loads(os.environ['MI_EXAMPLES'])[j][2]
        rows[i]=dict(source='auction',name=name,item_id=item,uid=1000+i,identity=i,id=i,
                     category='Weapon',quality=q,rarity=r,damage=d,accuracy=a,armour=None,
                     ends=now+offset,stamp=stamp,error=False,bids=1,price=price,
                     bonuses=[dict(title=title,value=value)])
        market_source.remember_seller(dict(id=i,seller=dict(name=seller,id=seller_id)),stamp)
        if i in (501,502):
            for k in range(6):
                aid=10*i+k
                await c.execute("""INSERT INTO auction_facts(id,item_id,name,category,rarity,
                  price,bids,damage,accuracy,quality,uid,sold,ended) VALUES
                  ($1,$2,$3,'Weapon',$4,$5,3,$6,$7,$8,$9,true,$10)""",
                  aid,item,name,r,price,d,a,q,30000+aid,now-(k+1)*86400)
                await c.execute("INSERT INTO auction_bonus VALUES($1,1,$2,$3)",aid,title,value)
    index.publish(stamp,rows)
    async with TestClient(TestServer(service.app)) as client:
        service.domain='127.0.0.1:'+str(client.port)
        pair=await client.post(overlay.PATH+'pair',json={},headers={'Host':service.domain,
               'X-Forwarded-Proto':'https','Authorization':'Overlay '+service.overlay.issue(812)})
        token=(await pair.json())['token']
        changes=[]
        original=overlay.change
        async def observe(conn,owner,body,at):
            result=await original(conn,owner,body,at)
            current=await auction_watch.watches(conn,owner)
            changes.append((listing(current,at,1),await page(conn,owner,'test',dict(view='Watches'))))
            return result
        with patch.object(overlay,'change',observe),patch.object(overlay,'active',index),patch.object(index,'target',AsyncMock()),patch(
                'utils.manual_research.fitted',return_value=dict(fitted(),cutoff=now-1)):
            proc=await asyncio.create_subprocess_exec('node.exe','tests/pda.cjs',env={
                **os.environ,'MI_ROLES':'1' if sample is ROLES else '',
                'MI_PAIRS':'1' if sample is PAIRS else '', 'MI_PORT':str(client.port),'MI_TEST_DEVICE':token})
            assert await asyncio.wait_for(proc.wait(),60)==0
            if sample is PAIRS or sample is ROLES:
                assert not changes
                return
            assert len(changes)==3 and all('MP5k' in view for pair in changes[:2] for view in pair)
            assert all('MP5k' not in view for view in changes[-1])
            assert not await auction_watch.watches(c,812)
