"""Offline sale-time study. Input is pseudonymous, sorted locally. Never load raw accounts."""
from collections import Counter, defaultdict
from datetime import date
import json
import math
from pathlib import Path
import sys
import zlib

import numpy as np

from utils.manual_model import features, predict, bucket
from utils.valuation import DAY, estimate


def midnight(month):
    return (date(2026, month, 1) - date(1970, 1, 1)).days * DAY


def read(path):
    rows = []
    for line in zlib.decompress(Path(path).read_bytes()).splitlines():
        aid, uid, t, item, r, k, p, d, a, arm, q, names, vals = json.loads(line)
        if uid is None or not item or not all(names) or None in vals or not 1 <= len(names) <= 2:
            continue
        sig = tuple(sorted(zip(names, map(float, vals))))
        rows.append((t, aid, uid, item, r, k, p, (d, a, arm, q), sig))
    return sorted(rows)


def splits(rows):
    seen = set()
    out = [[], [], [], []]
    for row in rows:
        part = sum(row[0] >= midnight(i) for i in (9, 11, 12))
        if not part or row[2] not in seen:
            out[part].append(row)
        seen.add(row[2])
    return out


def tree(X, y, w, idx, depth, fitted):
    weights = w[idx]
    weighted = weights*y[idx]
    total, mass = weighted.sum(), weights.sum()
    best = (0, None, None)
    if depth and len(idx) >= 300:
        for col, data in enumerate(X):
            codes = data[idx]
            a = np.bincount(codes, weighted, minlength=129).cumsum()[:-1]
            b = np.bincount(codes, weights, minlength=129).cumsum()[:-1]
            gain = a*a/(b+8) + (total-a)**2/(mass-b+8) - total**2/(mass+8)
            gain[(b < 25) | (mass-b < 25)] = 0
            cut = int(gain.argmax())
            if gain[cut] > best[0]:
                best = gain[cut], col, cut
    _, col, cut = best
    if col is None:
        value = round(.18*total/(mass+8), 6)
        fitted[idx] = value
        return value
    mask = X[col, idx] <= cut
    return [col, cut-64, tree(X,y,w,idx[mask],depth-1,fitted),
            tree(X,y,w,idx[~mask],depth-1,fitted)]


def train(rows, cutoff):
    items, levels, counts = defaultdict(list), defaultdict(list), Counter()
    repeats = Counter(r[2] for r in rows)
    for t, _, uid, i, r, k, p, stats, sig in rows:
        items[str(i)].append((k, stats))
        for name, v in sig:
            levels[r+':'+name].append(v)
        counts[str(i)+':'+r+':'+'+'.join(b for b,v in sig)] += 1
    model = dict(items={}, levels={}, counts=dict(counts), cutoff=cutoff, trees=[])
    for key, group in items.items():
        arr = np.array([[v or 0 for v in s] for k,s in group])
        model['items'][key] = [group[-1][0], *np.median(arr,axis=0).tolist(), round(math.log2(len(group)))]
    for key, vals in levels.items():
        model['levels'][key] = [float(np.mean(vals)), max(.5,float(np.std(vals))), min(vals), max(vals)]
    indices = []
    codes = []
    numeric = []
    for t, _, uid, i, r, k, p, stats, sig in rows:
        groups, x, _, _ = features(model,i,r,sig,stats,(cutoff-t)//DAY)
        if not indices:
            indices = [{} for _ in groups]
        codes.append([d.setdefault(g,len(d)) for d,g in zip(indices,groups)])
        numeric.append(x)
    X = np.array(codes,dtype=np.int32).T.copy()
    Z = np.clip(np.array(numeric,dtype=np.int32).T+64,0,128).copy()
    del codes, numeric
    w = np.array([2**((r[0]-cutoff)/(270*DAY))/math.sqrt(repeats[r[2]]) for r in rows])
    y = np.log([r[6] for r in rows])
    model['base'] = float(np.average(y,weights=w))
    residual = y-model['base']
    terms = [np.zeros(len(d)) for d in indices]
    penalty = [2,2,3,4,5,5,4,4,6,5,6] + [5]*8 + [8,12,14,12,9] + [14]*6
    # Coordinate descent over regularised categorical effects. Rare cells pool upward.
    for _ in range(9):
        for j, col in enumerate(X):
            residual += terms[j][col]
            effect = np.bincount(col,w*residual)/(np.bincount(col,w)+penalty[j])
            effect[np.bincount(col)<3] = 0
            terms[j] = effect
            residual -= effect[col]
    model['terms'] = [{key:round(float(v[j]),5) for key,j in d.items() if abs(v[j])>.0001}
                      for d,v in zip(indices,terms)]
    fitted = np.empty(len(y))
    for _ in range(24):
        model['trees'].append(tree(Z,np.clip(residual,-1,1),w,np.arange(len(y)),3,fitted))
        residual -= fitted
    return model


def as_sale(row):
    t, aid, uid, i, r, k, p, (d,a,arm,q), sig = row
    return dict(ended=t,id=aid,uid=uid,item_id=i,rarity=r,price=p,damage=d,accuracy=a,
                quality=q,armour=arm,bids=1,sold=True,category='Armor' if arm else 'Weapon',
                subtype=None if arm else k,bonuses=[dict(title=b,value=v) for b,v in sig])


def baseline(train_rows):
    pool = defaultdict(list)
    for row in train_rows:
        pool[row[3:5]].append(row)
    return {k:v[-500:] for k,v in pool.items()}


def centres(model,pool):
    items = defaultdict(list)
    for rows in pool.values():
        for t, _, _, i, r, k, p, stats, sig in rows:
            if t<model['cutoff']-365*DAY:
                continue
            try:
                keys = features(model,i,r,sig,stats)[0]
            except (KeyError,ValueError):
                continue
            items[keys[10]].append((keys[23],p))
    out = {}
    for key,rows in items.items():
        levels = defaultdict(list)
        for level,p in rows:
            levels[level].append(p)
        middle = np.median([p for _,p in rows[-30:]])
        out[key] = [len(rows),{k:[int(np.median(prices+[middle]*3)),len(prices)]
                              for k,prices in levels.items() if len(prices)>=3}]
    model['centres'] = out


def evaluate(model, pool, rows, method, calibration=None):
    combos = Counter()
    for key,n in model['counts'].items():
        combos[key.split(':',1)[1]] += n
    for row in rows:
        t,aid,uid,i,r,k,p,stats,sig = row
        names = tuple(b for b,v in sig)
        combo = r+':'+'+'.join(names)
        n = model['counts'].get(str(i)+':'+combo,0)
        group = bucket(r,len(sig),n)
        pred = None
        if method in ('median','hierarchy','sales-v1.1'):
            peers = [s for s in pool.get((i,r),[]) if s[0]>=t-365*DAY and
                     tuple(b for b,v in s[8])==names]
            if method=='sales-v1.1':
                pred = estimate(as_sale(row),map(as_sale,peers),t).value
            elif method=='median':
                pred = np.median([s[6] for s in peers[-10:]]) if peers else None
            else:
                prices = [s[6] for s in peers[-30:]]
                tight = [s[6] for s in peers if s[8]==sig]
                if prices:
                    pred = np.median(tight+[np.median(prices)]*3)
        elif combos[combo]>=5:
            try:
                inputs = features(model,i,r,sig,stats)
                pred = predict(model, inputs)
            except (ValueError,KeyError):
                pass
        interval = None
        if calibration is not None:
            if group not in calibration:
                pred = None
            elif pred:
                cal = calibration[group]
                interval = cal['lo']<=p/pred<=cal['hi']
        yield row,group,n,combos[combo],pred,interval


def metrics(data):
    ok = [s for s in data if s[4]]
    if not ok:
        return [len(data),0]
    e = np.array([pred/row[6]-1 for row,_,_,_,pred,_ in ok])
    ae = abs(e)
    return [len(data),len(ok),*[round(100*float(x),2) for x in
            (len(ok)/len(data),np.median(ae),np.mean(ae),np.median(e),np.quantile(ae,.9),
             np.mean(e>0),np.mean(e>.25),np.quantile(e/(1+e),.9),
             np.mean([bool(s[5]) for s in ok]) if ok[0][5]!=None else 0)]]


def calibrate(data):
    ratios = defaultdict(list)
    for row,g,_,_,p,_ in data:
        if p:
            ratios[g].append(row[6]/p)
    result = {}
    for g,values in sorted(ratios.items()):
        v = np.array(values)
        lo,hi = np.quantile(v,[.1,.9])
        error = np.median(abs(1/v-1))
        print(g,len(v),round(error,3),round(lo,3),round(hi,3))
        if len(v)>=60 and error<=.5 and lo>0:
            result[g] = dict(n=len(v),mae=round(error*100,1),lo=math.floor(lo*1000)/1000,
                             hi=math.ceil(hi*1000)/1000)
    return result


def breakdown(out):
    data = defaultdict(list)
    for sample in out:
        row,g,n,total,p,hit = sample
        _,_,_,_,rarity,kind,price,_,sig = row
        for label in [rarity,kind,'single' if len(sig)==1 else 'double',
                      'unseen' if not total else 'seen','no model matches' if not n else
                      '1-19' if n<20 else '20+', '1bn+' if price>=10**9 else 'below 1bn',
                      *['bonus '+b for b,_ in sig]]:
            data[label].append(sample)
    return {k:metrics(v) for k,v in sorted(data.items())}


def fit(rows,cutoff):
    training = [s for s in rows if s[0]<cutoff]
    model = train([s for s in training if s[7][3] and (s[7][2] or (s[7][0] and s[7][1]))],cutoff)
    pool = baseline(training)
    centres(model,pool)
    return model,pool


def run(path,stage):
    rows = read(path)
    training,validation,calibration,holdout = splits(rows)
    print('rows',len(rows),'split',*[len(x) for x in (training,validation,calibration,holdout)],flush=True)
    if stage=='validation':
        model,pool = fit(rows,midnight(9))
        for method in ('blend','boosted','ridge','median','hierarchy','sales-v1.1'):
            if method=='boosted':
                del model['centres']
            if method=='ridge':
                model['trees'] = []
            print(method,metrics(list(evaluate(model,pool,validation,method))),flush=True)
        return
    if stage!='release':
        raise ValueError(stage)
    model,pool = fit(rows,midnight(11))
    cal = calibrate(evaluate(model,pool,calibration,'blend'))
    print('calibration',cal)
    out = list(evaluate(model,pool,holdout,'blend',cal))
    results = {'manual':metrics(out)}
    print(results,flush=True)
    for method in ('median','hierarchy','sales-v1.1'):
        other = list(evaluate(model,pool,holdout,method))
        results[method] = metrics(other)
        results['manual on '+method] = metrics([s for s,b in zip(out,other) if b[4] and s[4]])
        results[method+' on manual'] = metrics([b for s,b in zip(out,other) if b[4] and s[4]])
    results.update(breakdown(out))
    for label in ('all',*cal):
        subset = [(row[6]/p,cal[g]['lo']) for row,g,n,total,p,_ in out if p and (g==label or label=='all')]
        if subset:
            print(label,'n, below 85%, below adjusted',len(subset),sum(v<.85 for v,l in subset),
                  sum(v<min(.85,l) for v,l in subset))
    print({k:v for k,v in results.items() if not k.startswith('bonus ')})
    Path('docs/manual_metrics.json').write_text(json.dumps(results,indent=1)+'\n')
    # Prospective refit only after scoring the untouched holdout.
    model,_ = fit(rows,1798306447)
    model['calibration'] = cal
    historical = Counter(r[4]+':'+ '+'.join(b for b,_ in r[8]) for r in rows if r[0]<midnight(11))
    model['established'] = sorted(k for k,n in historical.items() if n>=5)
    model['support'] = {}
    for key,n in model['counts'].items():
        combo = key.split(':',1)[1]
        model['support'][combo] = model['support'].get(combo,0)+n
    Path('utils/manual_fit.json').write_text(json.dumps(model,allow_nan=False,separators=(',',':'))+'\n')


if __name__=='__main__':
    run(*sys.argv[1:])
