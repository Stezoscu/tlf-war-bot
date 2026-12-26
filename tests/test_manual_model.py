from utils.manual_research import fitted, manual, score, prepare
from utils.manual_study import midnight, splits, metrics
from utils.valuation import DAY
from test_sparse_sales import TARGET


def test_first_observations_are_uid_disjoint():
    rows = [(midnight(m),j,u) for j,(m,u) in enumerate(
        [(7,1),(8,1),(9,1),(9,2),(10,2),(11,2),(11,3),(12,3),(12,4)])]
    groups = splits(rows)
    assert [[r[2] for r in part] for part in groups]==[[1,1],[2],[3],[4]]
    assert metrics([((0,0,0,0,0,0,100),None,None,None,125,True)])[9]==20


def test_predictive_bids_remain_personalised_outside_cache():
    from utils.manual_model import features
    args = (fitted(),247,'orange')
    stats = (62.38,61.81,None,171.92)
    assert features(*args,[('frenzy',8)],stats)==features(*args,[('frenzy',8.0)],stats)
    now = fitted()['cutoff']+60
    score.cache_clear()
    assert prepare({1:TARGET})[:2]==(1,1)
    a = manual(TARGET,{},now,True)
    assert a['maximum']==200_000_000 and a['binding'] and a['low']<a['value']<a['high']
    b = manual(dict(TARGET,uid=42,price=1),{},now,False)
    assert b['value']==a['value'] and 'maximum' not in b and score.cache_info().hits>=2
    assert manual(TARGET,{},now+61*DAY,True) is None
    assert manual(TARGET,{},now-100,True) is None
    for patch in [dict(damage=None),dict(conflict=True),dict(bonuses=[]),dict(rarity='unknown'),
                  dict(bonuses=[dict(title='Frenzy',value=9999)]),
                  dict(bonuses=TARGET['bonuses']+[dict(title='Unseen',value=1)])]:
        assert manual(dict(TARGET,**patch),{},now,True) is None


def test_double_margin_and_no_recent_evidence(monkeypatch):
    from utils import manual_research
    evidence = dict(value=100_000_000,cutoff=100,recent=3,floor=.707)
    monkeypatch.setattr(manual_research,'score',lambda key:evidence)
    result = manual(TARGET,{},110,True)
    assert result['resale']==70.7 and result['maximum']==58_579_000
    evidence['recent']=0
    assert 'maximum' not in manual(TARGET,{},110,True)


def test_shadow_refresh_comparison_keeps_holdout_separate():
    from utils.manual_refresh import first_seen, compare, schedule
    model=fitted()
    start=model['cutoff']
    rows=[(start+t,t,uid,247,'orange','Slashing',300000000,(62.38,61.81,None,171.92),
           (('frenzy',8.),)) for t,uid in [(-5,1),(0,1),(1,2),(2,2),(3,3)]]
    assert list(first_seen(rows,start, start+3))==[rows[2]]
    out=compare(rows,model,model,start+3)
    assert out['incumbent']==out['challenger'] and out['incumbent'][:2]==[1,1]
    assert schedule(model)['expires']=='2027-02-24'
    from utils.manual_research import maintenance
    assert [maintenance(start+n*DAY) for n in (0,30,45,61)]==['current','prepare','compare','expired']
