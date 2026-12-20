"""Portable calibrated nitrate ensemble. No training libraries are imported by the API."""
import math
import struct
from collections import defaultdict
from explain import NAMES, explain


def float_vector(values):
    # XGBoost compares single-precision values; the histogram model uses doubles.
    return [None if x is None else struct.unpack("f", struct.pack("f", x))[0] for x in values]


def sigmoid(x):
    return 1 / (1 + math.exp(-x)) if x >= 0 else math.exp(x) / (1 + math.exp(x))


def ensemble(model, vector):
    hist = explain(model["hist"], vector)
    xgb = explain(model["xgb"], float_vector(vector))
    scale, intercept = model["calibration"]
    weights = defaultdict(float)
    for info in (hist, xgb):
        for item in info["contributions"]:
            weights[item["feature"]] += scale * item["delta"] / 2
    baseline = intercept + scale * (hist["baseline"] + xgb["baseline"]) / 2
    logit = baseline + math.fsum(weights.values())
    contributions = [dict(feature=k, value=vector[NAMES.index(k)], delta=v)
                     for k, v in sorted(weights.items(), key=lambda kv: -abs(kv[1]))]
    return dict(method="calibrated histogram and XGBoost tree paths", unit="log_odds",
                baseline=baseline, contributions=contributions, raw_score=logit)


def forecast(model, vector):
    return sigmoid(ensemble(model, vector)["raw_score"])
