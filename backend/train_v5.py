"""Offline Phase 9 comparison. Freeze training and cutoff before looking up later labels."""
import json
import math
from collections import defaultdict

import numpy as np
import sklearn
import xgboost as xgb
from scipy.special import expit
from sklearn.linear_model import LogisticRegression
from threadpoolctl import threadpool_limits

from audit import SHA
from build_quality import recent_rows
from drift import reference, compare_distribution
from explain import NAMES
from multi import UNITS
from phase9 import forecast
from train import metrics
from train_v4 import (RAW, ROOT, classifier, development, interval, later, package,
                      reserved, vector, importance)


def fit(x, y):
    hist = classifier(10, 120, 10).fit(x, y)
    boost = xgb.XGBClassifier(objective="binary:logistic", tree_method="hist", base_score=.5,
        n_estimators=170, learning_rate=.045, max_depth=4, min_child_weight=10,
        reg_lambda=8, subsample=.85, colsample_bytree=.85, n_jobs=2, random_state=42).fit(x, y)
    return hist, boost


def margins(models, x):
    hist, boost = models
    h = hist.decision_function(x)
    b = boost.predict(x, output_margin=True).astype(float)
    return np.column_stack((h,b,(h+b)/2))


def platt(z, y):
    fit = LogisticRegression(C=1, max_iter=1000).fit(z[:,None], y)
    if fit.coef_[0,0] <= 0:
        raise ValueError("Calibration must preserve ranking")
    return [float(fit.coef_[0,0]), float(fit.intercept_[0])]


def calibrate(z, parameters):
    slope, intercept = parameters
    return expit(slope*z+intercept)


def choose_cutoff(p, y, years):
    # Predeclared development objective: highest mean F1 with >=82% recall in both folds.
    choices = []
    for cutoff in np.arange(10,61)/100:
        scores = []
        for end in (2022,2023):
            mask = years == end
            positives = y[mask].sum()
            flagged = p[mask] >= cutoff
            tp = y[mask][flagged].sum()
            if tp/positives < .82:
                break
            scores.append(2*tp/(positives+flagged.sum()))
        if len(scores)==2:
            choices.append((sum(scores)/2, float(cutoff)))
    return max(choices)[1]


def freeze(x, y, year, use):
    valid = use & (year >= 2022)
    rolling = np.zeros((len(y),3))
    for end in (2022,2023):
        train, val = use & (year<end), use & (year==end)
        assert year[train].max() < year[val].min()
        rolling[val] = margins(fit(x[train],y[train]), x[val])
    cal = platt(rolling[valid,2],y[valid])
    cut = [choose_cutoff(expit(z),y[valid],year[valid]) for z in rolling[valid].T]
    cut.append(choose_cutoff(calibrate(rolling[valid,2],cal),y[valid],year[valid]))
    models = fit(x[use],y[use])
    return models, dict(calibration=cal, thresholds=cut, train=int(use.sum()),
                       calibration_pairs=int(valid.sum()))


def portable_xgb(boost):
    # A binary logistic model with a fixed .5 intercept has zero initial margin.
    config = json.loads(boost.get_booster().save_raw(raw_format="json"))
    raw = config["learner"]["gradient_booster"]["model"]["trees"]
    trees, means = [], []
    for src in raw:
        assert not any(src["split_type"])
        tree = []
        for i,left in enumerate(src["left_children"]):
            value = float(np.float32(src["split_conditions"][i]))
            if left == -1:
                tree.append([value])
            else:
                # Convert XGBoost's strict < to <= with the lower adjacent double.
                tree.append([src["split_indices"][i],math.nextafter(value,-math.inf),
                             bool(src["default_left"][i]),left,src["right_children"][i]])
        weights = src["sum_hessian"]
        mu = [0.]*len(tree)
        for i in reversed(range(len(tree))):
            if len(tree[i])==1:
                mu[i]=tree[i][0]
            else:
                a,b = tree[i][-2:]
                mu[i]=(weights[a]*mu[a]+weights[b]*mu[b])/(weights[a]+weights[b])
        trees.append(tree)
        means.append(mu)
    return dict(bias=0., trees=trees, means=means)


def reliability(y, p):
    bins = []
    for i in range(10):
        mask = np.minimum((p*10).astype(int),9)==i
        if mask.any():
            bins.append(dict(bin=i,n=int(mask.sum()),mean=float(p[mask].mean()),
                             observed=float(y[mask].mean())))
    return dict(bins=bins, ece=sum(r["n"]*abs(r["mean"]-r["observed"]) for r in bins)/len(y))


def assess(models, spec, cohort):
    codes, vec, truth = zip(*cohort)
    assert len(codes)==len(set(codes))
    x,y=np.array(vec,float),np.array(truth)
    z=margins(models,x)
    values=[expit(z[:,i]) for i in range(3)]+[calibrate(z[:,2],spec["calibration"])]
    results={}
    for name,p,t in zip(("hist","xgboost","raw","v5"),values,spec["thresholds"],strict=True):
        results[name]=dict(**metrics(y,p,t),**reliability(y,p),cutoff=t)
    return dict(n=len(codes), positives=int(y.sum()), models=results),values[-1]


class Ensemble:
    def __init__(self, models, spec):
        self.models, self.spec = models,spec

    def predict_proba(self,x):
        p=calibrate(margins(self.models,x)[:,2],self.spec["calibration"])
        return np.column_stack((1-p,p))


def monitor(groups, raw, model):
    # Compare the latest valid forecast origins per year. Do not append them to the serving DB.
    all_rows = defaultdict(list)
    for key,history in groups.items():
        all_rows[key].extend(history)
    for r in raw:
        all_rows[r["station"]].append(r)
    windows={}
    for year in ("2023","2024","2025"):
        batch=[]
        for history in all_rows.values():
            past=sorted((r for r in history if r["date"][:4]<=year),key=lambda r:r["date"])
            if past and past[-1]["date"][:4]==year:
                row=dict(past[-1])
                row["score"]=forecast(model,vector(past)) if row["NO3"] is not None else None
                batch.append(row)
        windows[year]=batch
    keys=[*UNITS,"score"]
    base=reference(windows["2023"],keys)
    report={k:compare_distribution(base,windows[k],keys) for k in ("2024","2025")}
    return base,report


def followup(groups, raw):
    # Second visits excluded by the V4 first-visit protocol. At most one pair per station.
    rows=defaultdict(list)
    for r in raw:
        rows[r["station"]].append(r)
    for code, events in sorted(rows.items()):
        if len(events)<2:
            continue
        first, target = sorted(events,key=lambda r:r["date"])[:2]
        if first["NO3"] is None or target["NO3"] is None:
            continue
        if any(abs(first[k]-target[k])>.005 for k in ("latitude","longitude")):
            continue
        yield code,vector(groups.get(code,[])+[first]),int(target["NO3"]>45)


def write(name, data):
    path=ROOT/name
    path.write_text(json.dumps(data,allow_nan=False,separators=(",",":")),encoding="utf8")


def run():
    groups, pairs = development()
    vectors, years, truth, reserve=zip(*pairs)
    x,year,y,held=np.array(vectors,float),np.array(years),np.array(truth),np.array(reserve)
    models, spec = freeze(x,y,year,np.ones(len(y),bool))
    separate, separate_spec = freeze(x,y,year,~held)
    print("Frozen",spec,separate_spec,flush=True)
    model=dict(version="nitrate-v5", features=NAMES, calibration=spec["calibration"],
               cutoff=spec["thresholds"][-1],hist=package(models[0],spec["thresholds"][0]),
               xgb=portable_xgb(models[1]),sha256=SHA)
    native=Ensemble(models,spec)
    holdout,audit=later(groups,RAW)
    all_metrics,p=assess(models,spec,holdout)
    unused=[r for r in holdout if reserved(r[0])]
    disjoint,_=assess(separate,separate_spec,unused)
    assert len(holdout)==1026 and len(unused)==276
    check=np.array([v for _,v,_ in holdout],float)
    labels=np.array([t for _,_,t in holdout])
    # Runtime probabilities must reproduce native CPU inference on every pair and holdout.
    for vec,arr in [(vectors,x),([v for _,v,_ in holdout],check)]:
        np.testing.assert_allclose([forecast(model,v) for v in vec],
                                   native.predict_proba(arr)[:,1],rtol=0,atol=2e-6)
    recent,_=recent_rows(RAW)
    extra=list(followup(groups,recent))
    follow,_=assess(models,spec,extra)
    base,drift=monitor(groups,recent,model)
    old=json.loads((ROOT/"nitrate-v3.json").read_text())
    from prediction import score
    old_flags=np.array([score(old,v)>=old["cutoff"] for _,v,_ in holdout])
    ci=interval(labels,p>=model["cutoff"],old_flags)
    report=dict(version=model["version"],sha256=SHA,sklearn=sklearn.__version__,xgboost=xgb.__version__,
                spec=spec,station_spec=separate_spec,audit=audit,temporal=all_metrics,
                station_disjoint=disjoint,followup=follow,f1_delta_v3_ci=ci,
                importance=importance(native,check,labels,p),drift=drift,
                scope="Retrospective, same agency. Not external validation or a safety assessment.")
    write("nitrate-v5.json",model)
    write("evaluation-v5.json",report)
    write("drift-reference.json",base)
    for name in ("temporal","station_disjoint","followup"):
        print(name,report[name]["n"],report[name]["positives"])
        for k,r in report[name]["models"].items():
            print(k, {m:round(r[m],4) for m in ("precision","recall","f1","brier","average_precision","ece","cutoff") if r[m] is not None},r["confusion"])
    print("F1 difference interval",ci)


if __name__=="__main__":
    with threadpool_limits(limits=2):
        run()
