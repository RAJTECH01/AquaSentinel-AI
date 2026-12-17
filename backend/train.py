"""Fixed next-visit experiment. No future chemistry or target date as inputs."""
import csv
import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path

import joblib
import numpy as np
import sklearn
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (average_precision_score, brier_score_loss, confusion_matrix,
                             f1_score, precision_score, recall_score)
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier

from audit import SHA, parse_date
from multi import DATA, FIELDS, get_rows


def pairs(raw):
    if hashlib.sha256(raw.read_bytes()).hexdigest() != SHA:
        raise ValueError("Unexpected snapshot")
    dates = defaultdict(dict)
    with raw.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        next(reader)
        for r in reader:
            if r[4] in ("Dharmapuri", "Krishnagiri"):
                day = parse_date(r[9])
                if 2020 <= day.year <= 2023:
                    dates[r[0].strip()][day.isoformat()] = None
    for row in get_rows("""SELECT source_id,collected_at,id,parameter,value
                           FROM samples JOIN measurements ON samples.id=sample_id"""):
        events = dates[row["source_id"]]
        date = row["collected_at"]
        if events[date] is None:
            events[date] = {"id": row["id"]}
        events[date][row["parameter"]] = row["value"]
    for station, events in sorted(dates.items()):
        ordered = sorted(events.items())
        for (start, prev), (end, nxt) in zip(ordered, ordered[1:]):
            if prev and nxt:
                yield (station, start, end, prev["id"], nxt["id"],
                       [prev[k] for k in FIELDS], int(nxt["NO3"] > 45))


def metrics(y, scores, threshold=.5):
    pred = scores >= threshold
    return dict(precision=precision_score(y,pred) if pred.any() else None, recall=recall_score(y,pred),
                f1=f1_score(y,pred), average_precision=average_precision_score(y,scores),
                brier=brier_score_loss(y,scores), confusion=confusion_matrix(y,pred).tolist())


def run(raw):
    rows = list(pairs(raw))
    x = np.array([r[5] for r in rows], dtype=float)
    y = np.array([r[6] for r in rows])
    test = np.array([r[2][:4] == "2023" for r in rows])
    if not np.isfinite(x).all() or (len(rows),test.sum(),y[test].sum(),y[~test].sum()) != (691,191,102,242):
        raise ValueError("Unexpected cohort")
    models = dict(logistic=make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000)),
                  tree=DecisionTreeClassifier(max_depth=4,min_samples_leaf=12,random_state=42),
                  forest=RandomForestClassifier(n_estimators=300,min_samples_leaf=5,random_state=42))
    scores = {"previous_status": (x[test,list(FIELDS).index("NO3")] > 45).astype(float),
              "prevalence": np.full(test.sum(), y[~test].mean())}
    for name, model in models.items():
        model.fit(x[~test],y[~test])
        scores[name] = model.predict_proba(x[test])[:,1]
    report = dict(version="next-no3-v1", sha256=SHA, sklearn=sklearn.__version__,
                  target="Next visit NO3 >45 (assumed mg/L), research only",
                  features=list(FIELDS), development=500, development_positive=242,
                  test=191, test_positive=102, stations=len({r[0] for r in rows if r[2][:4]=='2023'}),
                  split="2020-22 development, 2023 rolling visits at known stations",
                  threshold=.5, status="Experimental, not released",
                  results={k:metrics(y[test],v) for k,v in scores.items()})
    joblib.dump((report,models),DATA/"research.joblib")
    with (DATA/"splits.csv").open("w",newline="") as f:
        writer=csv.writer(f)
        writer.writerow(["station","visit","target_date","input_id","target_id","split"])
        for r,t in zip(rows,test):
            writer.writerow([*r[:5],"test" if t else "development"])
    text=json.dumps(report,indent=2)
    (DATA/"comparison.json").write_text(text,encoding="utf8")
    print(text)


if __name__ == "__main__":
    run(Path(sys.argv[1]) if len(sys.argv)>1 else DATA/"TamilNadu.csv")



