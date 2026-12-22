from utils.onboarding import setup, checklist
from utils.opportunity import personal
from utils.planning import money
from utils import opportunity_store as db, auction_watch
from test_auction_database import cluster,isolated
from test_auction_watch import gear
from test_trading_ledger import setup as migrate
import pytest


def test_manual_only():
    settings={}
    setup(settings,dict(action='preset'))
    assert not settings.get('owned') and len(settings['rules'])==15
    setup(settings,dict(action='rule',name='Vanguard Gloves',preferred='Test',preferred_value='7',maximum='120'))
    setup(settings,dict(action='account',budget='99',available='50',dp_dollars='50',gbp_per_25='25'))
    item=dict(name='Vanguard Gloves',price=100,bonuses=[])
    assert not personal(item,settings)[0]
    assert personal(dict(item,price=99),settings)[0]
    assert '2.00 DP' in money(100,settings['goal_rates'])
    assert 'Holdings unknown' in str(checklist(settings))
    setup(settings,dict(action='owned',name='Vanguard Gloves',priority='4',slot='hands',equipped='yes',uid='128'))
    assert not personal(dict(item,price=50),settings)[0]


@pytest.mark.parametrize('fields',[dict(armour='nan'),dict(priority='0'),dict(target='200',maximum='50')])
def test_bad_settings(fields):
    with pytest.raises(ValueError):
        setup({},dict(action='rule',name='Axe',slot='melee',**fields))


@isolated
async def test_reminder_defaults(c,another):
    await migrate(c)
    await db.edit(c,1,lambda s:setup(s,dict(action='account',fifteen='no',five='yes',player='123')))
    data=gear()
    now=data['ends']-1200
    for owner in (1,2):
        await auction_watch.save(c,owner,1,now,add=True,data=data,stamp=now)
        row=(await auction_watch.watches(c,owner))[0]
        assert row['five']==(owner==1) and row['fifteen']==(owner==2)
    assert not (await db.profile(c,2))[0]
