import time
from unittest.mock import AsyncMock,patch

from test_auction_database import cluster,isolated
from test_trading_ledger import setup
from utils import overlay,sparse_sales as sparse
from utils.active_index import Index
from utils.valuation import Policy,DAY

NOW=int(time.time())
TARGET=dict(item_id=247,name='Katana',category='Weapon',source='auction',rarity='orange',
            uid=22534476639,auction=607051,price=92880001,stamp=NOW-900,ends=NOW+3600,
            damage=62.38,accuracy=61.81,quality=171.92,bonuses=[dict(title='Frenzy',value=8)],complete=True)


def sale(aid=577537,**kwargs):
    return {**dict(id=aid,item_id=247,name='Katana',category='Weapon',rarity='orange',uid=21353727259,
               price=310000001,ended=NOW-72*DAY,damage=61.45,accuracy=60.81,armour=None,quality=152.66,
               names=['frenzy'],vals=[8]),**kwargs}


def test_distinguish_repeat_rare_and_incomplete():
    rows=[sale(),sale(569213,uid=19164820776,price=330000000,ended=NOW-94*DAY),
          sale(603422,uid=18448128029,price=155000001,vals=[7],ended=NOW-9*DAY),
          sale(589583,uid=18223682524,names=['frenzy','parry'],vals=[7,53],price=1499000001),
          sale(579915,uid=18223682524,names=['frenzy','parry'],vals=[7,53],price=1705967451),
          sale(100,rarity='yellow'),sale(607051),sale(101,ended=NOW),sale(102,item_id=1)]
    out=sparse.describe(TARGET,rows,rows,NOW,Policy())
    assert out['original']==5 and out['close']==2 and out['units']==2
    assert out['near']==1 and out['other']==1 and out['last30']==0
    assert out['span']==[310000001,330000000] and len(out['examples'])==6
    repeats=[r for r in out['examples'] if r['uid']==18223682524]
    assert len(repeats)==2 and all(r['repeat'] and not r['close'] for r in repeats)
    assert out['examples'][0]['delta']['damage']==-.93
    for attrs in [dict(complete=False),dict(rarity=None),dict(damage=55),dict(accuracy=None)]:
        assert sparse.describe(dict(TARGET,**attrs),rows,[],NOW,Policy())['close']==0
    single=sparse.describe(TARGET,[sale()],[],NOW,Policy())
    assert single['close']==1 and single['span'] is None


@isolated
async def test_publication_reuse_and_manual_only(c,another):
    await setup(c)
    for i in range(2):
        await c.execute("""INSERT INTO auction_facts(id,ended,item_id,name,category,rarity,
            price,bids,damage,accuracy,quality,uid,sold)
            VALUES($1,$2,247,'Katana','Weapon','orange',$3,3,61.45,60.81,152.66,$4,true)""",
            600+i,NOW-(72+i)*DAY,310000001+i*19999999,200+i)
    await c.execute("INSERT INTO auction_bonus SELECT id,1,'Frenzy',8 FROM auction_facts")
    active=Index()
    active.publish(NOW-900,{607051:dict(TARGET,id=607051,identity=607051,armour=None,bids=1)})
    row=dict(source='auction',name='Katana',auction=607051,price=92880001)
    with patch.object(overlay,'active',active),patch.object(sparse,'_POOLS',sparse.OrderedDict()):
        first=(await overlay.batch(c,1,[row],NOW))[0]
        assert first['research']['close']==2 and first['below_peers']==70.0
        assert not first['fair'] and not first['resale'] and first['ceiling'] is None
        assert not first.get('manual_range') and first['profit'] is None
        assert len(sparse._POOLS)==2
        second=(await overlay.batch(c,2,[dict(row,price=400000000)],NOW+1))[0]
        assert second['research']==first['research'] and 'below_peers' not in second
        fake=AsyncMock()
        await sparse.pool(fake,247,NOW+299,365,None,NOW-900)
        fake.fetch.assert_not_called()
        await sparse.pool(fake,247,NOW+300,365,None,NOW-900)
        await sparse.pool(fake,247,NOW+301,365,None,NOW-1)
        assert fake.fetch.await_count==2
