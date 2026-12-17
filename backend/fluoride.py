"""Historical fluoride categories from AquaSentinel dossier v3, page 11."""
from math import isfinite

def classify(value, unit="mg/L", *, quarantined=False):
    if quarantined:
        return "quarantined"
    if value is None:
        return "not_tested"
    if unit != "mg/L" or isinstance(value, bool) or not isinstance(value, (float, int)) or not isfinite(value) or value < 0:
        raise ValueError("Expected a finite nonnegative fluoride result in mg/L")
    if value <= 1:
        return "within_fluoride_benchmark"
    if value <= 1.5:
        return "review"
    return "above_conditional_limit"
