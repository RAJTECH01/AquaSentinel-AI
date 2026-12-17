"""Offline audit of the pinned snapshot. Cutoffs are exploratory raw-scale values."""
import csv
import hashlib
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from statistics import median

FIELDS = dict(EC=10, pH=11, TDS=12, NO3=13, NO3_N=14, chloride=18, fluoride=24)
CORE = set(FIELDS) - {"NO3_N"}
PILOT = {"Dharmapuri", "Krishnagiri"}
SHA = "5d02896d335efe04fa3b36400a929432f8cf60e0a55145705306205d4afd673a"


def parse_date(s):
    for fmt in ("%d-%m-%Y", "%d-%b-%y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    raise ValueError(s)


def summarize(pairs, cutoff):
    out = {}
    for label in ("development", "holdout"):
        block = [p for p in pairs if (p[1].year <= 2022) == (label == "development")]
        positive = [p for p in block if p[3] > cutoff]
        out[label] = dict(pairs=len(block), stations=len({p[0] for p in block}),
                          positive=len(positive), positive_stations=len({p[0] for p in positive}),
                          rises=sum(p[2] <= cutoff for p in positive),
                          median_days=median(p[4] for p in block) if block else None)
    return out


def screen(events, target, cutoff):
    pairs = []
    missing = complete = conflicts = 0
    for code, dates in events.items():
        prev = None
        for date, values in sorted(dates.items()):
            valid = {k: next(iter(v)) for k, v in values.items() if len(v) == 1}
            if CORE - {target} <= valid.keys():
                missing += target not in values
                complete += target in valid
            conflicts += len(values.get(target, ())) > 1
            if prev and target in valid and target in prev[1]:
                pairs.append((code, date, prev[1][target], valid[target], (date-prev[0]).days))
            prev = date, valid
    return dict(exploratory_cutoff=cutoff, conflicting_dates=conflicts,
                complete_six=complete, missing_target_with_other_five=missing,
                all_recorded=summarize(pairs, cutoff),
                exclude_zero_sensitivity=summarize([p for p in pairs if min(p[2:4]) > 0], cutoff))


def audit(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != SHA:
        raise ValueError("Unexpected snapshot")
    stats = {k: Counter() for k in FIELDS}
    counts = Counter()
    groups = {"pilot": {}, "state": {}}
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = csv.reader(f)
        next(rows)
        for r in rows:
            counts["rows"] += 1
            date = parse_date(r[9])
            counts["named_month"] += r[9][3].isalpha()
            vals = {}
            for k, i in FIELDS.items():
                if not r[i].strip():
                    stats[k]["blank"] += 1
                    continue
                v = float(r[i])
                stats[k]["recorded"] += 1
                stats[k]["zero"] += v == 0
                vals[k] = v
            counts["NO3_zero_without_N"] += vals.get("NO3") == 0 and "NO3_N" not in vals
            if not 2020 <= date.year <= 2023:
                continue
            code = r[0].strip()
            try:
                ok = 8 <= float(r[7]) <= 14 and 76 <= float(r[8]) <= 81
            except ValueError:
                ok = False
            if not ok or code in ("", "-"):
                counts["excluded_location_or_id"] += 1
                continue
            for area, stations in groups.items():
                if area == "pilot" and r[4] not in PILOT:
                    continue
                counts[area+"_rows"] += 1
                counts[area+"_named_month"] += r[9][3].isalpha()
                event = stations.setdefault(code, {}).setdefault(date, defaultdict(set))
                for k, v in vals.items():
                    event[k].add(v)
    report = dict(sha256=SHA, counts=counts, parameters=stats, absent=["arsenic"])
    for area, stations in groups.items():
        report[area] = dict(stations=len(stations), dates=sum(map(len,stations.values())),
                            NO3=screen(stations,"NO3",45), fluoride=screen(stations,"fluoride",1.5))
    return report


if __name__ == "__main__":
    print(json.dumps(audit(Path(sys.argv[1])), indent=2))

