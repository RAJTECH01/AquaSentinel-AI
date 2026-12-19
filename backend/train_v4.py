"""Freeze candidates on 2020-23, then evaluate first subsequent visits once per station."""
import csv
import hashlib
import json
import math
from collections import Counter, defaultdict
from itertools import groupby
from pathlib import Path

import numpy as np
import sklearn
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import average_precision_score
from threadpoolctl import threadpool_limits

from audit import SHA, parse_date
from explain import NAMES, GROUPS, extended, explain
from prediction import features, score, visits
from train import metrics
from train_v3 import export

ROOT = Path(__file__).parent
RAW = ROOT/"data"/"TamilNadu.csv"


def reserved(code):
    return int(hashlib.sha256(("v4:"+code).encode()).hexdigest(),16)%4 == 0


def vector(rows):
    return extended(features(rows),rows)


def development():
    groups = {}
    pairs = []
    for code, group in groupby(visits(),key=lambda r:r["station"]):
        rows = groups[code] = list(group)
        for i, target in enumerate(rows[1:],1):
            if rows[i-1]["NO3"] is not None and target["NO3"] is not None:
                pairs.append((vector(rows[:i]),int(target["date"][:4]),int(target["NO3"]>45),reserved(code)))
    assert len(pairs)==14481 and max(p[1] for p in pairs)==2023
    return groups,pairs


def later(groups, raw):
    if hashlib.sha256(raw.read_bytes()).hexdigest()!=SHA:
        raise ValueError("Unexpected source snapshot")
    dates = defaultdict(lambda:defaultdict(list))
    counts = Counter()
    with raw.open(encoding="utf-8-sig",newline="") as f:
        reader = csv.reader(f)
        next(reader)
        for r in reader:
            day = parse_date(r[9])
            if day.year in (2024,2025):
                counts["rows"]+=1
                dates[r[0].strip()][day].append(r)
    holdout = []
    for code, by_day in sorted(dates.items()):
        day = min(by_day)
        counts["later_visits_skipped"] += len(by_day)-1
        if code not in groups:
            counts["unknown_station"]+=1
            continue
        rows = groups[code]
        last = rows[-1]
        assert last["date"]<day.isoformat()
        if last["NO3"] is None:
            counts["no_origin_nitrate"]+=1
            continue
        try:
            values = {float(r[13]) for r in by_day[day]}
            stable = all(abs(float(r[7])-last["latitude"])<=.005 and
                         abs(float(r[8])-last["longitude"])<=.005 for r in by_day[day])
        except ValueError:
            counts["invalid"]+=1
            continue
        if not stable or len(values)!=1 or not all(math.isfinite(v) and v>=0 for v in values):
            counts["conflict_or_moved"]+=1
            continue
        counts[str(day.year)]+=1
        holdout.append((code,vector(rows),int(values.pop()>45)))
    return holdout,dict(counts)


def classifier(leaves, steps, reg):
    return HistGradientBoostingClassifier(max_leaf_nodes=leaves,max_iter=steps,
            l2_regularization=reg,min_samples_leaf=35,learning_rate=.05,
            early_stopping=False,random_state=42)


def choose(x,year,y,held):
    # Exclude reserved stations entirely from all hyperparameter decisions.
    candidates = []
    for params in [(4,120,5),(6,160,5),(10,120,10),(8,220,15),(14,160,20)]:
        pred = np.zeros(len(y))
        for end in (2022,2023):
            fit = (year<end)&~held
            val = (year==end)&~held
            model = classifier(*params).fit(x[fit],y[fit])
            pred[val]=model.predict_proba(x[val])[:,1]
        for threshold in range(25,56):
            results=[]
            for end in (2022,2023):
                mask=(year==end)&~held
                flag=pred[mask]>=threshold/100
                tp=int(y[mask][flag].sum())
                results.append((2*tp/(int(flag.sum())+int(y[mask].sum())),tp/y[mask].sum()))
            if min(r[1] for r in results)>=.80:
                candidates.append((sum(r[0] for r in results)/2,threshold/100,params))
    return max(candidates)


def package(model,cutoff):
    data = export(model,cutoff)
    data.update(version="nitrate-v4",features=NAMES,means=[])
    for tree,(predictor,) in zip(data["trees"],model._predictors):
        nodes = predictor.nodes
        mean = [0.]*len(tree)
        for i in reversed(range(len(tree))):
            if len(tree[i])==1:
                mean[i]=tree[i][0]
            else:
                left,right=tree[i][-2:]
                mean[i]=float(sum(mean[j]*nodes[j]["count"] for j in (left,right))/nodes[i]["count"])
        data["means"].append(mean)
    return data


def freeze():
    groups,pairs = development()
    vectors,year,y,held = zip(*pairs)
    x,year,y,held = np.array(vectors,float),np.array(year),np.array(y),np.array(held)
    validation,cutoff,params=choose(x,year,y,held)
    independent=classifier(*params).fit(x[~held],y[~held])
    model=classifier(*params).fit(x,y)
    data=package(model,cutoff)
    np.testing.assert_allclose([score(data,v) for v in vectors],model.predict_proba(x)[:,1],atol=1e-12,rtol=0)
    print("Frozen:",validation,cutoff,params,flush=True)
    original = json.loads((ROOT/"nitrate-v3.json").read_text())
    params3 = json.loads((ROOT/"evaluation-v3.json").read_text())["params"]
    old = HistGradientBoostingClassifier(**params3).fit(x[year<2023,:18],y[year<2023])
    if export(old,original["cutoff"])!=original:
        raise ValueError("V3 recreation differs from the released model")
    means = package(old,original["cutoff"])["means"]
    (ROOT/"means-v3.json").write_text(json.dumps(means,separators=(",",":")))
    return groups,model,independent,data,old,dict(validation_f1=validation,cutoff=cutoff,
        params=params,development_pairs=len(y),disjoint_training_pairs=int((~held).sum()))


def importance(model,x,y,p):
    rng=np.random.default_rng(413)
    base=average_precision_score(y,p)
    out=[]
    for label,indices in GROUPS.items():
        indices=[i for i in indices if i<x.shape[1]]
        diffs=[]
        for _ in range(15):
            altered=x.copy()
            altered[:,indices]=x[rng.permutation(len(x))][:,indices]
            diffs.append(base-average_precision_score(y,model.predict_proba(altered)[:,1]))
        out.append(dict(group=label,drop=float(np.mean(diffs)),sd=float(np.std(diffs))))
    return sorted(out,key=lambda row:-row["drop"])


def interval(y,a,b):
    rng=np.random.default_rng(421)
    def f1(i,mask):
        return 2*y[i][mask[i]].sum()/(mask[i].sum()+y[i].sum())
    diff=[]
    for _ in range(2000):
        i=rng.integers(len(y),size=len(y))
        if y[i].sum():
            diff.append(f1(i,a)-f1(i,b))
    return np.quantile(diff,[.025,.975]).tolist()


def run():
    groups,model,independent,data,old,selection=freeze()
    holdout,audit=later(groups,RAW)
    codes,vectors,truth=zip(*holdout)
    x,y=np.array(vectors,float),np.array(truth)
    assert len(set(codes))==len(y)
    v3=json.loads((ROOT/"nitrate-v3.json").read_text())
    v3["means"]=json.loads((ROOT/"means-v3.json").read_text())
    np.testing.assert_allclose([explain(v3,v)["raw_score"] for v in vectors],
                               old.decision_function(x[:,:18]),atol=1e-11,rtol=0)
    previous=np.asarray([score(v3,v) for v in vectors])
    baseline=(x[:,3]>45).astype(float)
    p=model.predict_proba(x)[:,1]
    t=data["cutoff"]
    np.testing.assert_allclose([score(data,v) for v in vectors],p,atol=1e-12,rtol=0)
    np.testing.assert_allclose([explain(data,v)["raw_score"] for v in vectors],
                               model.decision_function(x),atol=1e-11,rtol=0)
    held=np.array([reserved(code) for code in codes])
    separate=independent.predict_proba(x[held])[:,1]
    report=dict(version=data["version"],sha256=SHA,sklearn=sklearn.__version__,selection=selection,
        audit=audit, n=len(y), positives=int(y.sum()),baseline=metrics(y,baseline),
        v3=metrics(y,previous,v3["cutoff"]),v4=metrics(y,p,t),
        f1_delta_v3_ci=interval(y,p>=t,previous>=v3["cutoff"]),
        f1_delta_baseline_ci=interval(y,p>=t,baseline>=.5),
        station_disjoint=dict(n=int(held.sum()),model=metrics(y[held],separate,t),
                              baseline=metrics(y[held],baseline[held])),
        importance=dict(v3=importance(old,x[:,:18],y,previous),v4=importance(model,x,y,p)))
    print(json.dumps(report,indent=2))
    (ROOT/"evaluation-v4.json").write_text(json.dumps(report,indent=2,allow_nan=False))
    (ROOT/"nitrate-v4.json").write_text(json.dumps(data,separators=(",",":"),allow_nan=False))


if __name__=="__main__":
    with threadpool_limits(limits=2):
        run()
