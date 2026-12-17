"""Tamil Nadu rolling next-visit experiment. Development selection precedes scoring."""
import csv
import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path

import joblib
import numpy as np
import sklearn
from sklearn.ensemble import RandomForestClassifier, HistGradientBoostingClassifier
from sklearn.metrics import f1_score
from threadpoolctl import threadpool_limits

from audit import SHA, parse_date
from multi import DATA, FIELDS
from train import metrics, pairs


def events(raw):
    if hashlib.sha256(raw.read_bytes()).hexdigest() != SHA:
        raise ValueError("Wrong snapshot")
    groups = defaultdict(lambda: defaultdict(lambda: defaultdict(set)))
    with raw.open(encoding="utf-8-sig", newline="") as f:
        rows = csv.reader(f)
        next(rows)
        for r in rows:
            d = parse_date(r[9])
            code = r[0].strip()
            if not 2020 <= d.year <= 2023 or code in ("", "-"):
                continue
            try:
                if not (8 <= float(r[7]) <= 14 and 76 <= float(r[8]) <= 81):
                    continue
            except ValueError:
                continue
            event = groups[code][d]
            for key, i in FIELDS.items():
                if r[i].strip():
                    event[key].add(float(r[i]))
    for code, visits in sorted(groups.items()):
        ordered = sorted(visits.items())
        history = []
        for (date, obs), (end, target) in zip(ordered, ordered[1:]):
            current = {k: next(iter(v)) for k, v in obs.items() if len(v) == 1}
            if "NO3" not in current:
                continue
            n = current["NO3"]
            history.append(n)
            if len(target.get("NO3", set())) != 1:
                continue
            features = [current.get(k, np.nan) for k in FIELDS]
            features += [date.month, len(history), np.mean(history), np.median(history),
                         np.mean(np.array(history) > 45), np.mean(history[-3:]),
                         n-history[-2] if len(history)>1 else np.nan]
            yield code, date.isoformat(), end.isoformat(), features, int(next(iter(target["NO3"]))>45)


def experiment(raw):
    rows = list(events(raw))
    pilot = {(r[0],r[1],r[2]):r[-1] for r in pairs(raw) if r[2][:4]=="2023"}
    x = np.array([r[3] for r in rows])
    y = np.array([r[-1] for r in rows])
    year = np.array([int(r[2][:4]) for r in rows])
    known = np.array([r[:3] in pilot for r in rows])
    if (len(rows),sum(year==2023),sum(known)) != (14481,4156,191):
        raise ValueError("Cohort mismatch")
    assert all(pilot[r[:3]] == r[-1] for r in rows if r[:3] in pilot)
    val = year == 2022
    models = {
        "forest": RandomForestClassifier(n_estimators=180,min_samples_leaf=10,random_state=42),
        "boost": HistGradientBoostingClassifier(max_iter=100,max_leaf_nodes=12,learning_rate=.05,
                                                early_stopping=False,random_state=42)}
    selection = {}
    for name, model in models.items():
        model.fit(x[year<2022],y[year<2022])
        prob = model.predict_proba(x[val])[:,1]
        score, cutoff = max((float(f1_score(y[val],prob>=t)),t) for t in [.25,.3,.35,.4,.45,.5,.55,.6])
        selection[name] = dict(f1=score,cutoff=cutoff)
    best = max(selection,key=lambda k:selection[k]["f1"])
    threshold = selection[best]["cutoff"]
    report = dict(version="state-v2",sha256=SHA, sklearn=sklearn.__version__, selection_2022=selection,
                  model=best, threshold=threshold, train=int(sum(year<2023)), status="research only",
                  features=list(FIELDS)+["month","count","mean","median","fraction_above","mean3","change"])
    def evaluate(model, mask):
        p = model.predict_proba(x[mask])[:,1]
        prev = (x[mask,list(FIELDS).index("NO3")]>45).astype(float)
        ids = np.unique([r[0] for r,m in zip(rows,mask) if m],return_inverse=True)[1]
        def counts(pred):
            truth = y[mask]
            return np.stack([np.bincount(ids,weights=w) for w in
                             (2*truth*pred,truth+pred.astype(int))],axis=1)
        block = np.column_stack([counts(p>=threshold),counts(prev)])
        rng = np.random.default_rng(42)
        differences = []
        for _ in range(2000):
            a,b,c,d = block[rng.integers(len(block),size=len(block))].sum(axis=0)
            if b and d:
                differences.append(a/b-c/d)
        return dict(f1_delta_station_bootstrap95=np.quantile(differences,[.025,.975]).tolist(),
                    n=int(mask.sum()),positive=int(y[mask].sum()),
                    stations=len({r[0] for r,m in zip(rows,mask) if m}),
                    baseline=metrics(y[mask],prev), model=metrics(y[mask],p,threshold))
    model = models[best].fit(x[year<2023],y[year<2023])
    report["state"] = evaluate(model,year==2023)
    report["pilot"] = evaluate(model,known)
    joblib.dump((model,threshold,report["features"]),DATA/"state-v2.joblib")
    grouped = np.array([int(hashlib.sha256(r[0].encode()).hexdigest(),16)%5==0 for r in rows])

    # Independent fixed configuration for station-disjoint check below.
    check = HistGradientBoostingClassifier(max_iter=100,max_leaf_nodes=12,learning_rate=.05,
                                            early_stopping=False,random_state=42)
    train = (year<2023)&~grouped
    check.fit(x[train],y[train])
    report["station_disjoint_boost_fixed_050"] = dict(n=int(sum(grouped&(year==2023))),
        scores=metrics(y[grouped&(year==2023)],check.predict_proba(x[grouped&(year==2023)])[:,1]))
    with (DATA/"state-splits.csv").open("w",newline="") as f:
        writer=csv.writer(f)
        writer.writerow(["station","start","target","group_holdout"])
        writer.writerows([*r[:3],int(g)] for r,g in zip(rows,grouped))
    text=json.dumps(report,indent=2)
    (DATA/"state-comparison.json").write_text(text,encoding="utf8")
    print(text)


if __name__ == "__main__":
    with threadpool_limits(limits=2):
        experiment(Path(sys.argv[1]) if len(sys.argv)>1 else DATA/"TamilNadu.csv")

