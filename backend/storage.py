"""Local SQLite store for a single pinned historical snapshot."""
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from fluoride import classify

DATA = Path(__file__).parent / "data"
DB = DATA / "monitoring.sqlite3"
RULE = "fluoride-v3"


def connect(path=DB):
    db = sqlite3.connect(path, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    return db


def seed(payload, path=DB):
    with closing(connect(path)) as db, db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS snapshot(
          id INTEGER PRIMARY KEY CHECK(id=1), sha256 TEXT NOT NULL, source TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS readings(
          row INTEGER PRIMARY KEY, station TEXT NOT NULL, name TEXT, district TEXT,
          lat REAL, lon REAL, date TEXT NOT NULL, fluoride_mg_l REAL NOT NULL,
          flag TEXT NOT NULL, UNIQUE(station,date));
        CREATE TABLE IF NOT EXISTS alerts(
          reading_id INTEGER REFERENCES readings(row), rule TEXT NOT NULL,
          category TEXT CHECK(category IN ('exceedance','review')),
          acknowledged_at TEXT, PRIMARY KEY(reading_id,rule));
        """)
        db.execute("INSERT OR IGNORE INTO snapshot VALUES(1,?,?)",
                   (payload["sha256"], payload["source"]))
        if db.execute("SELECT sha256 FROM snapshot").fetchone()[0] != payload["sha256"]:
            raise ValueError("Use a separate database for a new snapshot")
        for r in payload["readings"]:
            flag = classify(r["fluoride_mg_l"])
            if flag != r["flag"] or flag == "not_tested":
                raise ValueError("Invalid measured record")
            db.execute("""INSERT INTO readings VALUES
                (:row,:station,:name,:district,:lat,:lon,:date,:fluoride_mg_l,:flag)
                ON CONFLICT(row) DO NOTHING""", r)
            if dict(db.execute("SELECT * FROM readings WHERE row=?", (r["row"],)).fetchone()) != r:
                raise ValueError("Changed record in pinned snapshot")
            if flag in ("review", "above_conditional_limit"):
                category = "review" if flag == "review" else "exceedance"
                db.execute("""INSERT INTO alerts(reading_id,rule,category)
                    VALUES(?,?,?) ON CONFLICT(reading_id,rule) DO NOTHING""",
                           (r["row"], RULE, category))


def snapshot(path=DB):
    with closing(connect(path)) as db:
        meta = dict(db.execute("SELECT source,sha256 FROM snapshot").fetchone())
        rows = [dict(r) for r in db.execute("SELECT * FROM readings ORDER BY station,date")]
        return dict(**meta, ml_status="ML not validated", readings=rows)


def queue(category=None, pending=False, path=DB):
    with closing(connect(path)) as db:
        return [dict(r) for r in db.execute("""
            SELECT a.*,r.station,r.district,r.date,r.fluoride_mg_l,s.sha256,s.source,
                   'historical' AS kind
            FROM alerts a JOIN readings r ON r.row=a.reading_id CROSS JOIN snapshot s
            WHERE (? IS NULL OR a.category=?) AND (?=0 OR acknowledged_at IS NULL)
            ORDER BY a.category,r.date DESC,r.row""", (category,category,pending))]


def acknowledge(row, path=DB):
    with closing(connect(path)) as db, db:
        return db.execute("""UPDATE alerts SET acknowledged_at=CURRENT_TIMESTAMP
            WHERE reading_id=? AND rule=? AND acknowledged_at IS NULL""",
                          (row,RULE)).rowcount


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--ack", type=int)
    args = parser.parse_args()
    if args.ack is None:
        seed(json.loads((DATA/"pilot.json").read_text(encoding="utf8")))
        print(len(snapshot()["readings"]), "measurements loaded")
    else:
        print(acknowledge(args.ack), "updated")
