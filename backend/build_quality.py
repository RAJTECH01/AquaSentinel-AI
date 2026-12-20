"""Build read-only quality views without extending the prediction training snapshot."""
import csv
import hashlib
import json
from contextlib import closing
from pathlib import Path
import sys

from audit import SHA, parse_date
from multi import FIELDS, DATA
from quality import analyze
from state_db import STATE
from storage import connect


def recent_rows(raw):
    if hashlib.sha256(raw.read_bytes()).hexdigest() != SHA:
        raise ValueError("Unreviewed government snapshot. Recheck units, dates and columns.")
    rows, seen = [], set()
    paired = consistent = 0
    with raw.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        header = next(reader)
        if header[13:15] != ["Nitrate (NO3)", "Nitrate N (NO3-N)"]:
            raise ValueError("Check nitrate basis")
        for line, record in enumerate(reader, 2):
            day = parse_date(record[9])
            if day.year not in (2024, 2025):
                continue
            station = record[0].strip()
            key = station, day
            lat, lon = float(record[7]), float(record[8])
            if (station in ("", "-") or key in seen or
                    not (8 <= lat <= 14 and 76 <= lon <= 81)):
                raise ValueError(f"Check station, date or location on line {line}")
            seen.add(key)
            values = {k: float(record[c]) if record[c].strip() else None
                      for k, c in FIELDS.items()}
            if values["NO3"] is not None and record[14].strip():
                paired += 1
                consistent += abs(values["NO3"] - 4.428 * float(record[14])) <= 0.001
            rows.append(dict(station=station, date=day.isoformat(), district=record[4],
                             latitude=lat, longitude=lon, **values))
    return rows, dict(pairs=paired, matching_ratio=consistent)


def historical_rows(path):
    groups = {}
    with closing(connect(path)) as db:
        for row in db.execute("""SELECT s.id,s.source_id,m.parameter,m.value,m.qualifier
                FROM samples s JOIN measurements m ON m.sample_id=s.id"""):
            item = groups.setdefault(row["id"], dict(station=row["source_id"], conflicts=[]))
            if row["qualifier"] == "conflict":
                item["conflicts"].append(row["parameter"])
            elif row["qualifier"] == "recorded":
                item[row["parameter"]] = row["value"]
    return list(groups.values())


def build(raw, path=STATE, target=DATA):
    recent, nitrate = recent_rows(raw)
    historical = historical_rows(path)
    if len(recent) != 1061 or len(historical) != 16929:
        raise ValueError("Unexpected coverage, review source before publishing")
    views = {
        "recent": analyze(recent, detail=True, source="recent"),
        "historical": analyze(historical, source="historical"),
    }
    views["recent"].update(nitrate_basis=nitrate, last_sample=max(r["date"] for r in recent),
                           districts=len({r["district"] for r in recent}))
    for name, view in views.items():
        view["sha256"] = SHA
        assert view["slots"] == sum(view[k] for k in ("recorded","missing","conflict","invalid"))
        dest = target / f"quality-{name}.json"
        tmp = dest.with_suffix(".tmp")
        tmp.write_text(json.dumps(view, allow_nan=False, separators=(",", ":")), encoding="utf8")
        tmp.replace(dest)
        print(name, {k:v for k,v in view.items() if k not in ("parameters","visits","sha256")})


if __name__ == "__main__":
    build(Path(sys.argv[1]) if len(sys.argv)>1 else DATA / "TamilNadu.csv")
