import time
from unittest.mock import patch

from test_auction_database import cluster, isolated
from test_trading_ledger import setup
from utils import active_index, market_source, overlay
from utils.overlay_match import clean_name, locate, Research


def test_circulation_suffix():
    for name in ['Luger (Very Common 737921)', 'Luger (Very', 'Luger Very Common: 737,921',
                 'Luger (Very Rare 5)', 'Luger (737,921 in circulation)']:
        assert clean_name(name)=='Luger'
    for name in ['Five-seveN','Type 98 Anti Tank','Bushmaster Carbon 15','Commonwealth']:
        assert clean_name(name)==name


def fixture():
    now=int(time.time())
    index=active_index.Index()
    rows={}
    for aid,item,name,d,a,ends,bonus,value in [
        (606644,489,'Luger',44.61,56.29,2662,'Execute',19),
        (606645,18,'Fiveseven',61.28,57.19,2679,'Specialist',35)]:
        rows[aid]=dict(source='auction',identity=aid,id=aid,item_id=item,name=name,damage=d,
                       accuracy=a,armour=None,price=70000000,quality=178.97,category='Weapon',
                       uid=1000+aid,ends=now+ends,stamp=now-1100,error=False,bids=9,
                       rarity='orange',bonuses=[dict(title=bonus,value=value)])
        market_source.remember_seller(dict(id=aid,seller=dict(name='Player',id=100)),now-1100)
    index.publish(now-1100,rows)
    row=dict(source='auction',item_id=18,name='Luger',seller='Player',seller_id=100,
             damage=44.61,accuracy=56.29,approx=now+2758,price=106300001)
    return index,rows,now,row


def test_catalogue_disagreement_requires_corroboration():
    index,rows,now,row=fixture()
    x,kind,info=locate(index,row,{},now)
    assert kind=='Identified' and x['id']==606644 and len(info['catalogue_candidates'])==2
    assert locate(index,dict(row,name='Five-seveN',item_id=489),{},now)[0]['id']==606644
    for bad in [dict(row,seller_id=999),dict(row,seller='Someone'),dict(row,approx=now+100),
                dict(row,auction=606645),dict(row,uid=11),dict(row,damage=55),
                dict(row,bonuses=[dict(title='Specialist',value=35)]),
                {k:v for k,v in row.items() if k!='approx'}]:
        assert locate(index,bad,{},now)[1] not in ('Verified','Identified')
    rows[606645].update(damage=44.61,accuracy=56.29)
    index.publish(now-1100,rows)
    assert locate(index,row,{},now)[1]=='Ambiguous'
    assert locate(index,row,{},now+1801)[0] is None


@isolated
async def test_model_outside_recent_window(c,another):
    await setup(c)
    now=int(time.time())
    await c.execute("""INSERT INTO auction_facts(id,item_id,name,category,sold,ended)
                      VALUES(1,18,'Fiveseven','Weapon',true,$1)""",now-60000)
    await c.execute("""INSERT INTO auction_facts(id,item_id,name,category,sold,ended)
                      SELECT i,489,'Luger','Weapon',true,$1::bigint-i FROM generate_series(2,25002) i""",now)
    research=Research({})
    assert await research.resolve(c,dict(item_id=18,name='Five-seveN'))=={(18,'weapon')}
    assert not await research.resolve(c,dict(item_id=489,name='Five-seveN'))


@isolated
async def test_two_owner_rows_and_ambiguous_ticket(c,another):
    await setup(c)
    index,rows,now,row=fixture()
    with patch.object(overlay,'active',index):
        first=dict(row,item_id=489,name='Luger (Very')
        second=dict(row,name='Fiveseven (Very Common 631742)',damage=61.28,accuracy=57.19,
                    price=70315552,approx=now+2775,bonuses=rows[606645]['bonuses'])
        results=await overlay.batch(c,811,[first,second,row],now)
        assert [x['id'] for x in results]==[606644,606645,606644]
        assert all(x.get('ticket') for x in results)
        rows[606645].update(damage=44.61,accuracy=56.29)
        index.publish(now-1100,rows)
        result=(await overlay.batch(c,811,[row],now))[0]
        assert result['match']=='Ambiguous' and not result.get('ticket')
