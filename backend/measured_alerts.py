"""Historical queue derived from immutable sample values and versioned rules."""
from contextlib import closing
from assessment import VERSION, classify
from cloud import configured, store, with_acknowledgements
from storage import DB, RULE, acknowledge, connect


def alerts(parameter=None, pending=False, path=DB):
    with closing(connect(path)) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS acknowledgements(
            sample_id INTEGER, parameter TEXT, version TEXT, acknowledged_at TEXT NOT NULL,
            PRIMARY KEY(sample_id,parameter,version),
            FOREIGN KEY(sample_id,parameter) REFERENCES measurements(sample_id,parameter))""")
        rows = db.execute("""
            SELECT m.sample_id, m.parameter, value, unit, unit_status, source_id, collected_at,
                   CASE WHEN m.parameter='fluoride' THEN a.acknowledged_at
                        ELSE b.acknowledged_at END AS acknowledged_at
            FROM measurements m JOIN samples s ON m.sample_id=s.id
            LEFT JOIN alerts a ON a.reading_id=s.id AND a.rule=?
            LEFT JOIN acknowledgements b ON b.sample_id=s.id AND b.parameter=m.parameter AND b.version=?
            WHERE (? IS NULL OR m.parameter=?)
            ORDER BY collected_at DESC, m.sample_id, m.parameter
        """, (RULE,VERSION,parameter,parameter))
        result = []
        for row in rows:
            if pending and row["acknowledged_at"]:
                continue
            status = classify(row["parameter"],row["value"],row["unit"])
            if status in ("outside_limit","above_acceptable_conditional_range"):
                result.append(dict(row, status=status, kind="historical", standard=VERSION,
                                   category="exceedance" if status=="outside_limit" else "review"))
        return with_acknowledgements(result,pending) if path==DB else result


def ack(sample_id, parameter, path=DB):
    if not any(r["sample_id"] == sample_id for r in alerts(parameter,True,path)):
        return 0
    if path==DB and configured():
        return store("ack",sample=sample_id,parameter=parameter,version=VERSION)
    if parameter == "fluoride":
        return acknowledge(sample_id,path)
    with closing(connect(path)) as db, db:
        return db.execute("INSERT OR IGNORE INTO acknowledgements VALUES(?,?,?,CURRENT_TIMESTAMP)",
                          (sample_id,parameter,VERSION)).rowcount


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("sample_id",type=int)
    parser.add_argument("parameter")
    args = parser.parse_args()
    print(ack(args.sample_id,args.parameter),"updated")

