"""Distribution checks on one latest visit per station, independent of safety screening."""
import math
from bisect import bisect_right
from collections import defaultdict
import json
from pathlib import Path
from statistics import quantiles
from multi import UNITS

MIN_SIZE = 100


def histogram(values, cuts):
    counts = [0] * (len(cuts) + 2)
    for value in values:
        counts[-1 if value is None else bisect_right(cuts, value)] += 1
    return counts


def reference(rows, keys):
    result = {}
    for key in keys:
        values = [r.get(key) for r in rows]
        valid = [v for v in values if v is not None]
        cuts = sorted(set(quantiles(valid, n=10, method="inclusive")))
        result[key] = dict(cuts=cuts, counts=histogram(values, cuts))
    return result


def compare_distribution(baseline, rows, keys=UNITS):
    results = {}
    for key in keys:
        item = baseline[key]
        original = item["counts"]
        current = histogram([r.get(key) for r in rows], item["cuts"])
        enough = min(sum(current[:-1]), sum(original[:-1])) >= MIN_SIZE
        def frequencies(counts):
            return [(n + .5) / (sum(counts) + .5 * len(counts)) for n in counts]
        psi = sum((p-q)*math.log(p/q) for p,q in zip(frequencies(original), frequencies(current)))
        state = ("insufficient" if not enough else "high" if psi >= .25
                 else "watch" if psi >= .1 else "low")
        results[key] = dict(psi=round(psi, 5) if enough else None, status=state,
                            missing=current[-1], valid=sum(current[:-1]),
                            reference_missing=original[-1])
    return dict(n=len(rows), minimum=MIN_SIZE, reference_n=sum(next(iter(baseline.values()))["counts"]),
                reference_year=2023, features=results,
                thresholds=dict(watch=.10, high=.25),
                warning="PSI is a distribution check. Sampling mix and missingness can shift it.")

def upload_monitor(rows, *, recent_window=False):
    """Admin-only batch diagnostics. Never fit a model or pool histories across uploads."""
    from prediction import artifact, features
    from explain import extended
    from phase9 import forecast
    base = json.loads(Path(__file__).with_name("drift-reference.json").read_text())
    model = artifact("v5")
    grouped = defaultdict(list)
    for row in rows:
        grouped[row["station"]].append(row)

    def estimate(history):
        last = history[-1]
        if last["NO3"] is None:
            return None
        if any(r.get(k) is not None and r[k] > 1e30 for r in history for k in UNITS):
            return None
        if any(abs(last[k]-r[k]) > .005 for r in history for k in ("latitude", "longitude")):
            return None
        try:
            return forecast(model, extended(features(history), history))
        except (OverflowError, ValueError):
            return None

    year = max(row["date"][:4] for row in rows) if recent_window else None
    batch, outcomes = [], []
    for history in grouped.values():
        history.sort(key=lambda r: r["date"])
        if year is None or history[-1]["date"].startswith(year):
            batch.append(dict(history[-1], score=estimate(history)))
        # Only the first target later than the entire published source is eligible.
        # Assess the preceding visit without using the later measurement as a feature.
        for i in range(1,len(history)):
            target = history[i]
            if target["date"] <= "2025-07-09":
                continue
            if target["NO3"] is not None and all(
                    abs(target[k]-history[i-1][k]) <= .005 for k in ("latitude","longitude")):
                probability = estimate(history[:i])
                if probability is not None:
                    outcomes.append((probability, int(target["NO3"] > 45)))
            break
    stats = compare_distribution(base, batch, [*UNITS,"score"])
    if year is not None:
        stats["window_year"] = int(year)
    n = len(outcomes)
    positives = sum(y for p,y in outcomes)
    eligible = n >= MIN_SIZE and 0 < positives < n
    stats["later_outcomes"] = dict(n=n, positives=positives, after="2025-07-09",
        brier=sum((p-y)**2 for p,y in outcomes)/n if eligible else None,
        observed=positives/n if eligible else None,
        predicted=sum(p for p,y in outcomes)/n if eligible else None)
    return stats
