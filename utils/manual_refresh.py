"""Offline challenger study. No live file writes, automatic promotion or provider access."""
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

from utils.manual_research import fitted
from utils.manual_study import DAY, calibrate, evaluate, fit, metrics, read


def schedule(model):
    return {k:datetime.fromtimestamp(model['cutoff']+d*DAY,timezone.utc).date().isoformat()
            for k,d in [('prepare',30),('compare',45),('expires',60)]}


def first_seen(rows, start, end):
    seen=set()
    for row in rows:
        if row[0]>=end:
            break
        if row[0]>=start and row[2] not in seen:
            yield row
        seen.add(row[2])


def candidate(rows, cutoff):
    start=cutoff-30*DAY
    before,pool=fit(rows,start)
    calibration=calibrate(evaluate(before,pool,first_seen(rows,start,cutoff),'blend'))
    support=Counter()
    for key,n in before['counts'].items():
        support[key.split(':',1)[1]]+=n
    model,_=fit(rows,cutoff)
    model['calibration']=calibration
    model['established']=sorted(k for k,n in support.items() if n>=5)
    model['support']=dict(support)
    return model


def compare(rows, incumbent, challenger, end):
    start=max(incumbent['cutoff'],challenger['cutoff'])
    sample=list(first_seen(rows,start,end))
    def results(model):
        out=[]
        for row,g,n,total,p,hit in evaluate(model,{},sample,'blend',model['calibration']):
            combo=row[4]+':'+'+'.join(b for b,_ in row[8])
            if combo not in model['established'] or row[0]>=model['cutoff']+60*DAY:
                p=hit=None
            out.append((row,g,n,total,p,hit))
        return out
    old,new=results(incumbent),results(challenger)
    pairs=[(a,b) for a,b in zip(old,new) if a[4] and b[4]]
    return dict(incumbent=metrics(old),challenger=metrics(new),
                common_incumbent=metrics([a for a,b in pairs]),
                common_challenger=metrics([b for a,b in pairs]),
                disposition='research only, never auto-promote')


def run(cutoff,end,*paths):
    incumbent=fitted()
    assert incumbent['cutoff']<cutoff<end and paths
    rows=sorted(row for path in paths for row in read(path))
    if len({r[1] for r in rows})!=len(rows):
        raise ValueError('Overlapping auction samples')
    target=Path(paths[0]).with_name(f'manual-{cutoff}.candidate.json')
    if target.exists():
        challenger=json.loads(target.read_text(encoding='utf8'))
        if challenger['cutoff']!=cutoff:
            raise ValueError('Unexpected fit date')
    else:
        challenger=candidate(rows,cutoff)
    print(schedule(incumbent))
    print(compare(rows,incumbent,challenger,end))
    # Exclusive creation in a separate, ignored directory beside the local input.
    if target.exists():
        return
    with target.open('x',encoding='utf8') as f:
        json.dump(challenger,f,allow_nan=False,separators=(',',':'))


if __name__=='__main__':
    run(int(sys.argv[1]),int(sys.argv[2]),*sys.argv[3:])
