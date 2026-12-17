"""Historical screening only. The source CSV does not declare concentration units."""
from math import isfinite
from multi import UNITS

VERSION = "IS 10500:2012 (second revision), selected parameters v1"
LIMITS = {"pH": (6.5, 8.5, None), "NO3": (None, 45, None),
          "TDS": (None, 500, 2000), "fluoride": (None, 1, 1.5),
          "chloride": (None, 250, 1000)}


def classify(key, value, unit):
    if value is None:
        return "missing"
    if unit != UNITS[key] or not isfinite(value) or value < 0 or (key == "pH" and value > 14):
        return "invalid"
    if key not in LIMITS:
        return "informational"
    low, high, conditional = LIMITS[key]
    if low is not None and value < low:
        return "outside_limit"
    if value <= high:
        return "within_acceptable"
    if conditional is not None and value <= conditional:
        return "above_acceptable_conditional_range"
    return "outside_limit"


def evaluate(rows):
    by_key = {r["parameter"]: r for r in rows}
    results = {}
    for key in UNITS:
        r = by_key.get(key, {})
        results[key] = {**r, "status": classify(key, r.get("value"), r.get("unit"))}
    return dict(standard=VERSION, limits_min_max_conditional=LIMITS,
                condition="Conditional ceiling applies only in absence of an alternate source. Availability unknown.",
                safety="unverified", unavailable_in_dataset=["arsenic", "microbiology"],
                warning="Historical screening only. Concentration and EC units assumed from parameter names.",
                results=results)

