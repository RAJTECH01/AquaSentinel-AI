"""Phase 8 data quality. Diagnostic flags never change readings or the model."""
from collections import Counter
from statistics import quantiles
from math import isfinite

from assessment import VERSION, LIMITS, classify
from multi import UNITS

MIN_ROWS = 8


def flag_bounds(values):
    if len(values) < MIN_ROWS:
        return None
    low, _, high = quantiles(values, n=4, method="inclusive")
    spread = high - low
    if spread <= 0:
        return None
    bounds = (low - 1.5 * spread, high + 1.5 * spread)
    return bounds if all(map(isfinite, bounds)) else None


def analyze(rows, *, detail=False, source="upload"):
    """Compute per-parameter fences within one cohort. Public uploads get counts only."""
    params, slots = {}, len(rows) * len(UNITS)
    checks = [dict(outside=[], conditional=[], outliers=[], gaps=[]) for _ in rows]
    for key, unit in UNITS.items():
        counts = Counter(recorded=0, missing=0, conflict=0, invalid=0, outliers=0,
                         outside=0, conditional=0)
        valid = []
        for i, row in enumerate(rows):
            value = row.get(key)
            status = ("conflict" if key in row.get("conflicts", ()) else
                      classify(key, value, unit))
            if status in ("missing", "conflict", "invalid"):
                counts[status] += 1
                checks[i]["gaps"].append(key)
                continue
            valid.append((i, value))
            counts["recorded"] += 1
            if status in ("outside_limit", "above_acceptable_conditional_range"):
                group = "outside" if status == "outside_limit" else "conditional"
                checks[i][group].append(key)
                counts[group] += 1
        bounds = flag_bounds([v for _, v in valid])
        if bounds:
            for i, value in valid:
                if value < bounds[0] or value > bounds[1]:
                    counts["outliers"] += 1
                    checks[i]["outliers"].append(key)
        params[key] = dict(counts, unit=unit, assessed=bounds is not None,
                           limits=LIMITS.get(key))
        if detail and bounds:
            params[key]["fences"] = bounds

    total = {k: sum(p[k] for p in params.values()) for k in
             ("recorded", "missing", "conflict", "invalid", "outside", "conditional", "outliers")}
    result = dict(source=source, standard=VERSION, method="1.5 x IQR", minimum=MIN_ROWS,
                  units="assumed" if source != "upload" else "upload_contract",
                  samples=len(rows), stations=len({r["station"] for r in rows}),
                  slots=slots, parameters=params, **total)
    if detail:
        result["visits"] = [
            dict(station=r["station"], date=r["date"], lat=r["latitude"], lon=r["longitude"],
                 district=r.get("district"), values={k: r.get(k) for k in UNITS}, **check)
            for r, check in zip(rows, checks)
        ]
    return result
