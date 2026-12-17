"""Import the retained pilot rows without modifying legacy alert identities."""
import csv
import hashlib
import json
from contextlib import closing
from math import isfinite
from storage import DATA, DB, connect, seed
from audit import SHA, parse_date

FIELDS = {"EC": 10, "pH": 11, "TDS": 12, "NO3": 13, "chloride": 18, "fluoride": 24}
UNITS = {k: "mg/L" for k in FIELDS}
UNITS.update(EC="uS/cm", pH="unitless")


def expand(raw, payload, path=DB):
    if hashlib.sha256(raw.read_bytes()).hexdigest() != SHA or payload["sha256"] != SHA:
        raise ValueError("Unrecognized file")
    wanted = {x["row"]: x for x in payload["readings"]}
    sources, samples, measurements = {}, [], []
    with raw.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        header = next(reader)
        for n, r in enumerate(reader, 2):
            if n not in wanted:
                continue
            x = wanted[n]
            if (r[0].strip(), parse_date(r[9]).isoformat(), float(r[24])) != (
                    x["station"], x["date"], x["fluoride_mg_l"]):
                raise ValueError(f"Row mismatch {n}")
            sources[x["station"]] = (x["station"], x["name"], x["district"], r[3])
            samples.append((n, x["station"], x["date"], x["lat"], x["lon"]))
            for key, i in FIELDS.items():
                original = r[i].strip()
                v = float(original) if original else None
                if v is not None and (not isfinite(v) or v < 0 or (key == "pH" and v > 14)):
                    raise ValueError(f"Invalid {key} at {n}")
                measurements.append((n, key, header[i], original, v, UNITS[key],
                                     "unitless" if key == "pH" else "assumed"))
    if len(samples) != 799 or len(sources) != 105 or len(wanted) != len(samples):
        raise ValueError("Unexpected pilot cohort")
    seed(payload, path)
    with closing(connect(path)) as db, db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS sources(
          id TEXT PRIMARY KEY,name TEXT,district TEXT,state TEXT,
          source_type TEXT DEFAULT 'monitoring station');
        CREATE TABLE IF NOT EXISTS samples(
          id INTEGER PRIMARY KEY REFERENCES readings(row),
          source_id TEXT NOT NULL REFERENCES sources(id),collected_at TEXT NOT NULL,
          latitude REAL,longitude REAL,dataset_id INTEGER DEFAULT 1 REFERENCES snapshot(id),
          UNIQUE(source_id,collected_at));
        CREATE TABLE IF NOT EXISTS measurements(
          sample_id INTEGER NOT NULL REFERENCES samples(id),parameter TEXT NOT NULL,
          original_column TEXT,original_value TEXT,value REAL,unit TEXT,unit_status TEXT,
          PRIMARY KEY(sample_id,parameter));
        """)
        db.executemany("INSERT INTO sources(id,name,district,state) VALUES(?,?,?,?) ON CONFLICT(id) DO NOTHING", sources.values())
        db.executemany("INSERT INTO samples(id,source_id,collected_at,latitude,longitude) VALUES(?,?,?,?,?) ON CONFLICT(id) DO NOTHING", samples)
        db.executemany("INSERT INTO measurements VALUES(?,?,?,?,?,?,?) ON CONFLICT(sample_id,parameter) DO NOTHING", measurements)
        if set(map(tuple, db.execute("SELECT * FROM measurements"))) != set(measurements):
            raise ValueError("Measurement mismatch")
        if db.execute("PRAGMA foreign_key_check").fetchall():
            raise ValueError("Foreign key mismatch")


def get_rows(sql, args=(), path=DB):
    with closing(connect(path)) as db:
        return [dict(r) for r in db.execute(sql, args)]


if __name__ == "__main__":
    import sys
    from pathlib import Path
    expand(Path(sys.argv[1]) if len(sys.argv)>1 else DATA/"TamilNadu.csv",
           json.loads((DATA/"pilot.json").read_text(encoding="utf8")))

