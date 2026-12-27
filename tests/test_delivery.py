"""Authenticated loopback tests. Recreate visible data without retaining player identifiers."""
import asyncio
import json
import os
import time
from unittest.mock import patch, AsyncMock

from aiohttp.test_utils import TestServer,TestClient

from test_auction_database import isolated,cluster
from test_auction_watch import Pool
from test_trading_ledger import setup
from utils import active_index,overlay,market_source
from utils.dashboard import Dashboard
from utils.manual_research import fitted
from utils.auction_outcomes import forward_sample
from utils.opportunity_store import record_args
from test_sparse_sales import TARGET

CASES = [
    (17,'Beretta 92FS','Seller-One',53.67,56.17,11000001,108.34,'yellow','Quicken',54),
    (438,'Cricket Bat','Second',27.8,48.31,1000001,161.06,'yellow','Roshambo',61),
    (397,'Flail','Second',78.54,33.61,1000001,131.51,'yellow','Motivation',15),
    (110,'Leather Bullwhip','Second',35.93,59.49,1000001,164.16,'orange','Motivation',22),
    (26,'AK-47','AnotherSeller',70.11,62.65,631541516,247.6,'red','Specialist',42),
    (241,'Bushmaster Carbon 15','Seller-One',55.57,60.87,20000001,94.44,'yellow','Slow',20),
]


@isolated
async def test_six_auction_delivery(c,another):
    await setup(c)
    service = Dashboard(Pool(c),'test.up.railway.app')
    service.ready = True
    now = int(time.time())
    stamp = now-970
    index = active_index.Index()
    rows,visible = {},[]
    for i,(item,name,seller,d,a,price,q,r,title,value) in enumerate(CASES,100):
        shown = dict(source='auction',name=name,seller=seller,damage=d,accuracy=a,price=price)
        visible.append(shown)
        rows[i] = dict(shown,item_id=item,uid=200+i,identity=i,id=i,quality=q,rarity=r,
                       category='Weapon',ends=now+4000,stamp=stamp,error=False,bids=1,armour=None,
                       bonuses=[dict(title=title,value=value)])
        del rows[i]['seller']
        market_source.remember_seller(dict(id=i,seller=dict(name=seller)),stamp)
    index.publish(stamp,rows)
    async with TestClient(TestServer(service.app)) as client:
        service.domain='127.0.0.1:'+str(client.port)
        heads={'Host':service.domain,'X-Forwarded-Proto':'https'}
        code=service.overlay.issue(811)
        async def post(op,key,body):
            res=await client.post(overlay.PATH+op,json=body,headers={**heads,'Authorization':'Overlay '+key})
            assert res.status==200
            return await res.json()
        token=(await post('pair',code,{}))['token']
        with patch.object(overlay,'active',index),patch.object(index,'target',AsyncMock()) as fetch,patch(
                'utils.manual_research.fitted',return_value=dict(fitted(),cutoff=now-1)):
            results=(await post('assess',token,dict(rows=visible)))['rows']
            assert len(results)==6 and all(r['match']=='Identified' and r['prediction'] and r['ticket'] for r in results)
            if os.getenv('MARKET_BROWSER_TEST'):
                proc=await asyncio.create_subprocess_exec('node.exe','tests/delivery.cjs',env={
                    **os.environ,'MI_PORT':str(client.port),'MI_SAMPLE':json.dumps(visible),'MI_TEST_DEVICE':token})
                assert await asyncio.wait_for(proc.wait(),40)==0
            rows[100]['bonuses']=[]
            index.publish(stamp,rows)
            example=(await post('assess',token,dict(rows=visible[:1])))['rows'][0]
            assert example['ticket'] and not example.get('prediction')
            fetch.assert_not_awaited()


@isolated
async def test_missing_in_published_scope(c,another):
    from test_active_index import snapshot,VISIBLE
    await setup(c)
    now=int(time.time())
    await c.execute("""INSERT INTO auction_facts(id,item_id,name,category,sold,ended)
                       VALUES(780,9,'Scimitar','Weapon',true,$1)""",now-400)
    index=active_index.Index()
    index.publish(now-1400,{})
    with patch.object(overlay,'active',index),patch.object(
            active_index.finder,'retrieve',AsyncMock(return_value=snapshot())) as fetch:
        await overlay.prepare(Pool(c),[VISIBLE,VISIBLE])
        await overlay.prepare(Pool(c),[VISIBLE])
        assert fetch.await_count==1 and index.scope(9,now)[1]


def test_forward_predictions_are_separate_and_preclose_only():
    now=fitted()['cutoff']+10
    x=dict(TARGET,identity=44,stamp=now-900,ends=now+60)
    d=dict(item=x,evaluated=now,policy=dict(cost=0),evidence=dict(net=None),
           personal=False,resale=False,ceiling=None,kind='silent',reasons=[])
    checks=json.loads(record_args(1,1,d)[-1])['checks']
    assert checks[0]['predicted'] and checks[0]['fair'] is None and 'checks' not in d
    sale=dict(uid=x['uid'],item_id=x['item_id'],price=checks[0]['predicted'],ended=now+60,sold=True)
    assert forward_sample({44:checks},{44:sale},now+100)==(1,[])
    assert forward_sample({44:checks},{44:sale},now+100,'predicted')==(1,[0])
    assert forward_sample({44:checks},{44:dict(sale,ended=now)},now+100,'predicted')==(0,[])


@isolated
async def test_waiting_for_index(c,another):
    await setup(c)
    with patch.object(overlay,'active',active_index.Index()):
        row=dict(source='auction',name='Flail',seller='Second',damage=78.54,accuracy=33.61)
        result=(await overlay.batch(c,811,[row],int(time.time())))[0]
        assert result['retry_index'] and result['identity_reason']=='index refreshing'
        assert 'ticket' not in result


def test_delivery_metrics_separate_limits_and_valuations():
    rows=[dict(id=1,fair=200,prediction=dict(value=230)),
          dict(id=2,prediction=dict(value=90,maximum=60)),
          dict(id=3,research=dict(examples=[{}])),dict(id=4),
          dict(match='Ambiguous'),dict(retry_index=True)]
    totals=overlay.delivery_counts([dict(r,source='auction') for r in rows]+[dict(source='market')])
    assert totals==dict(auctions=6,matched=4,valued=2,maximum=1,research=1,
                        unsupported=1,unresolved=1,temporary=1)


@isolated
async def test_timeout_keeps_cached_prediction_and_transaction(c,another):
    from test_sparse_sales import TARGET
    from utils.manual_research import prepare
    await setup(c)
    now=fitted()['cutoff']+100
    x=dict(TARGET,id=501,identity=501,error=False,stamp=now-950,ends=now+3600)
    index=active_index.Index()
    index.publish(x['stamp'],{501:x})
    assert prepare({501:x})[1]==1
    async def timeout(*args):
        await c.execute("SET LOCAL statement_timeout='10ms'")
        await c.execute('SELECT pg_sleep(0.1)')
    with patch.object(overlay,'active',index),patch.object(overlay,'active_value',timeout):
        async with c.transaction():
            result=(await overlay.batch(c,811,[dict(source='auction',auction=501,name='Katana')],now))[0]
            assert result['temporary'] and result['prediction']['value'] and result['ticket']
            assert 'maximum' not in result['prediction'] and not result['resale']
            assert await c.fetchval('SELECT 1')==1


@isolated
async def test_complete_attributes_during_refresh_are_research_only(c,another):
    from test_sparse_sales import TARGET
    await setup(c)
    now=fitted()['cutoff']+100
    await c.execute("""INSERT INTO auction_facts(id,item_id,name,category,sold,ended)
                     VALUES(801,247,'Katana','Weapon',true,$1)""",now-50)
    row={k:TARGET[k] for k in ('item_id','name','source','damage','accuracy','quality','bonuses','rarity','complete','price')}
    with patch.object(overlay,'active',active_index.Index()),patch.object(
            overlay.db,'evaluate',AsyncMock(return_value=dict(fair=None))):
        a,b=await overlay.batch(c,811,[row,dict(row,complete=False)],now)
        assert a['prediction']['value'] and 'maximum' not in a['prediction']
        assert not a.get('ticket') and not a.get('id') and not a.get('resale')
        assert not b.get('prediction')
