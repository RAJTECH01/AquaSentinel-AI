"""Select on 2022 only, refit through 2022 and check portable inference on 2023."""
import json
from itertools import groupby
import numpy as np
import sklearn
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import f1_score, recall_score
from threadpoolctl import threadpool_limits
from audit import SHA
from train import metrics
from prediction import ARTIFACT, visits, features, score


def examples():
    for _, group in groupby(visits(), key=lambda r:r["station"]):
        rows = list(group)
        for i, target in enumerate(rows[1:],1):
            if rows[i-1]["NO3"] is not None and target["NO3"] is not None:
                yield features(rows[:i]), int(target["date"][:4]), int(target["NO3"]>45)


def export(model, cutoff):
    trees = []
    for tree, in model._predictors:
        trees.append([[float(n["value"])] if n["is_leaf"] else
                      [int(n["feature_idx"]),float(n["num_threshold"]),bool(n["missing_go_to_left"]),
                       int(n["left"]),int(n["right"])] for n in tree.nodes])
    return dict(version="nitrate-v3",cutoff=cutoff,bias=float(model._baseline_prediction.item()),trees=trees)


def train():
    vectors, year, y = zip(*examples())
    x, year, y = np.asarray(vectors,float), np.array(year), np.array(y)
    val, test = year==2022, year==2023
    assert len(y)==14481 and sum(test)==4156
    candidates = []
    for leaves in (5,10,16):
        for iterations in (80,160):
            model = HistGradientBoostingClassifier(max_leaf_nodes=leaves,max_iter=iterations,
                l2_regularization=3, min_samples_leaf=30,learning_rate=.05,early_stopping=False,random_state=42)
            model.fit(x[year<2022],y[year<2022])
            p = model.predict_proba(x[val])[:,1]
            for t in range(30,61,2):
                if recall_score(y[val],p>=t/100)>=.78:
                    candidates.append((float(f1_score(y[val],p>=t/100)), t/100, model))
    f1, cutoff, best = max(candidates,key=lambda row:row[:2])
    best.fit(x[~test],y[~test])
    p = best.predict_proba(x[test])[:,1]
    data = export(best, cutoff)
    portable = [score(data,v) for v,m in zip(vectors,test) if m]
    np.testing.assert_allclose(portable,p,atol=1e-12,rtol=0)
    report = dict(sha256=SHA, sklearn=sklearn.__version__, params=best.get_params(),
                  validation_f1=f1, cutoff=cutoff, test_year=2023, n=int(sum(test)),
                  test=metrics(y[test],p,cutoff),baseline=metrics(y[test],(x[test,3]>45).astype(float)))
    print(json.dumps(report,indent=2))
    ARTIFACT.with_name("evaluation-v3.json").write_text(json.dumps(report,indent=2))
    ARTIFACT.write_text(json.dumps(data,separators=(",",":")))


if __name__=="__main__":
    with threadpool_limits(limits=2):
        train()
