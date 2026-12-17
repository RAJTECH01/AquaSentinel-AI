"""Station-level screening only. No predictive model is fitted."""
from collections import defaultdict
from itertools import combinations
from math import asin, cos, radians, sin, sqrt, floor
from statistics import median


def distance(a, b):
    y, z = radians(a["lat"]), radians(b["lat"])
    dx = radians(a["lon"] - b["lon"])
    h = sin((z-y)/2)**2 + cos(y)*cos(z)*sin(dx/2)**2
    return 12742000 * asin(sqrt(h))


def assess(rows):
    groups = defaultdict(list)
    for r in rows:
        groups[r["station"]].append(r)
    excluded, positives, districts = [], [], {}
    for code, group in sorted(groups.items()):
        dates = len({r["date"] for r in group})
        span = max((distance(a, b) for a, b in combinations(group, 2)), default=0)
        if dates < 2 or span > 100:
            excluded.append(dict(station=code, dates=dates, span_m=round(span, 2)))
            continue
        district = group[0]["district"]
        districts[district] = districts.get(district, 0) + 1
        value = median(r["fluoride_mg_l"] for r in group)
        if value > 1.5:
            cell = [floor(median(r[k] for r in group)*5) for k in ("lat","lon")]
            positives.append(dict(station=code, district=district,
                                  median_mg_l=value, cell=cell))
    cells = len({tuple(p["cell"]) for p in positives})
    return dict(status="ML not validated", eligible=sum(districts.values()),
                eligible_by_district=districts, excluded=excluded, positives=positives,
                positive_cells=cells, cell_size_degrees=0.2,
                reason="Insufficient independent positive regions" if cells < 2
                else "Requires spatial holdout and baseline evaluation")
