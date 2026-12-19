"""Feature contract and exact additive tree-path explanations in raw log odds."""
import math
import statistics

NAMES = ("EC","pH","TDS","NO3","chloride","fluoride","month","visits","mean","median",
         "fraction_above","recent_mean","change","latitude","longitude","minimum","maximum",
         "spread","previous","opposite_season","weighted_mean","ratio","recent_fraction","ec_change")
GROUPS = {
    "nitrate": [3,7,8,9,10,11,12,15,16,17,18,19,20,21,22],
    "conductivity": [0,2,23], "location":[13,14], "season":[6],
    "chloride":[4], "pH":[1], "fluoride":[5],
}


def extended(base, rows):
    last = rows[-1]
    history = [r["NO3"] for r in rows if r["NO3"] is not None]
    # Earlier observations from the opposite half-year, typically the next visit season.
    opposite = [r["NO3"] for r in rows if r["NO3"] is not None and
                r["date"][5:7] != last["date"][5:7]]
    weights = [0.65**i for i in range(len(history))]
    ec = last["EC"]
    delta = ec-rows[-2]["EC"] if len(rows)>1 and ec is not None and rows[-2]["EC"] is not None else None
    return base + [history[-2] if len(history)>1 else None,
                   statistics.mean(opposite) if opposite else None,
                   sum(w*v for w,v in zip(weights,reversed(history)))/sum(weights),
                   last["NO3"]/ec if ec else None,
                   statistics.mean(n>45 for n in history[-3:]), delta]


def branch(node, vector):
    feature, threshold, missing_left, left, right = node
    value = vector[feature]
    return left if (missing_left if value is None else value<=threshold) else right


def explain(model, vector):
    baseline = model["bias"]
    deltas = {}
    for tree, means in zip(model["trees"],model["means"],strict=True):
        index = 0
        baseline += means[0]
        while len(tree[index])>1:
            node = tree[index]
            child = branch(node,vector)
            key = node[0]
            deltas[key] = deltas.get(key,0.) + means[child]-means[index]
            index = child
    ordered = sorted(deltas,key=lambda k:-abs(deltas[k]))
    contributions = [dict(feature=NAMES[k],value=vector[k],delta=deltas[k]) for k in ordered]
    return dict(method="training-weighted tree paths",unit="log_odds",
                baseline=baseline,contributions=contributions,
                raw_score=baseline+math.fsum(deltas.values()))
