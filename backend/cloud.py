"""Supabase RPC for mutable data. SQLite is used only for local development."""
import json
import os
from contextlib import closing
from urllib.request import Request, urlopen
from urllib.error import URLError
from fastapi import HTTPException
from storage import connect, DATA

LOCAL = DATA / "imports.sqlite3"


def configured():
    return bool(os.getenv("AQUA_SUPABASE_URL") or os.getenv("RENDER"))


def store(op, **payload):
    if not configured():
        return local(op, payload)
    try:
        base = os.environ["AQUA_SUPABASE_URL"].rstrip("/")
        if not base.startswith("https://"):
            raise ValueError
        req = Request(base+"/rest/v1/rpc/aqua_store",
                      data=json.dumps(dict(op=op,payload=payload),allow_nan=False).encode(),
                      headers={"apikey":os.environ["AQUA_SUPABASE_KEY"],
                               "x-aqua-token":os.environ["AQUA_STORE_TOKEN"],
                               "Content-Type":"application/json"})
        with urlopen(req,timeout=15) as response:
            return json.load(response)
    except (KeyError, ValueError, URLError, OSError):
        raise HTTPException(503,"Cloud storage unavailable") from None


def local(op, payload):
    with closing(connect(LOCAL)) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS imports(id TEXT PRIMARY KEY,filename TEXT,
                    row_count INTEGER,created_at TEXT DEFAULT CURRENT_TIMESTAMP,content TEXT)""")
        db.execute("""CREATE TABLE IF NOT EXISTS reviews(id TEXT PRIMARY KEY REFERENCES imports(id),
                     status TEXT NOT NULL, reviewed_at TEXT NOT NULL, summary TEXT)""")
        db.execute("""CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY,dataset TEXT NOT NULL,
                     kind TEXT, samples INTEGER, exceedances INTEGER,created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                     sent_at TEXT,retry_after TEXT DEFAULT CURRENT_TIMESTAMP, attempts INTEGER DEFAULT 0)""")
        if op=="history":
            return [dict(r) for r in db.execute("""SELECT i.id,filename,row_count,created_at,
                    coalesce(r.status,'pending') status,reviewed_at FROM imports i
                    LEFT JOIN reviews r ON r.id=i.id ORDER BY i.rowid DESC""")]
        if op=="read":
            row = db.execute("SELECT content FROM imports WHERE id=?",(payload["id"],)).fetchone()
            return json.loads(row[0]) if row else []
        if op=="approved":
            return [dict(r) for r in db.execute("""SELECT i.id,i.row_count,r.reviewed_at
                    FROM imports i JOIN reviews r ON r.id=i.id WHERE r.status='approved'
                    ORDER BY r.reviewed_at DESC""")]
        if op=="summary":
            row = db.execute("SELECT summary FROM reviews WHERE status='approved' AND id=?",
                             (payload["id"],)).fetchone()
            return json.loads(row[0]) if row else []
        db.execute("""CREATE TABLE IF NOT EXISTS drift_runs(
                    dataset TEXT REFERENCES imports(id), version TEXT,
                    checked_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    report TEXT NOT NULL, alert_event INTEGER REFERENCES events(id),
                    PRIMARY KEY(dataset,version))""")
        if op=="drift_pending":
            return [dict(r) for r in db.execute("""SELECT i.id,r.reviewed_at
                FROM imports i JOIN reviews r ON r.id=i.id AND r.status='approved'
                LEFT JOIN drift_runs d ON d.dataset=i.id AND d.version=?
                WHERE d.dataset IS NULL ORDER BY r.reviewed_at,i.id LIMIT 2""", (payload["version"],))]
        if op=="drift_run":
            by_event = "event" in payload
            condition = "d.alert_event=?" if by_event else "d.version=?"
            value = payload["event"] if by_event else payload["version"]
            row = db.execute(f"""SELECT d.report,strftime('%Y-%m-%dT%H:%M:%SZ',d.checked_at) checked_at,
                    CASE WHEN e.sent_at IS NOT NULL THEN 'accepted'
                         WHEN e.id IS NOT NULL THEN 'queued' ELSE 'not_queued' END email
                FROM drift_runs d JOIN reviews r ON r.id=d.dataset AND r.status='approved'
                LEFT JOIN events e ON e.id=d.alert_event WHERE d.dataset=? AND {condition}""",
                             (payload["id"],value)).fetchone()
            return dict(report=json.loads(row["report"]), checked_at=row["checked_at"],
                        email=row["email"]) if row else []
        if op=="drift_record":
            db.execute("BEGIN IMMEDIATE")
            eligible = db.execute("""SELECT 1 FROM reviews WHERE id=? AND status='approved'
                               AND reviewed_at=?""", (payload["id"],payload["reviewed_at"])).fetchone()
            if not eligible:
                return {"recorded":False}
            report=payload["report"]
            inserted=db.execute("""INSERT OR IGNORE INTO drift_runs(dataset,version,report)
                                   VALUES(?,?,?)""", (payload["id"],payload["version"],json.dumps(report)))
            if not inserted.rowcount:
                return {"recorded":False}
            if report["high"]:
                event=db.execute("""INSERT INTO events(dataset,kind,samples) VALUES(?,'model_drift',?)""",
                                 (payload["id"],report["n"]))
                db.execute("UPDATE drift_runs SET alert_event=? WHERE dataset=? AND version=?",
                           (event.lastrowid,payload["id"],payload["version"]))
            return {"recorded":True}
        if op=="mail_counts":
            return dict(db.execute("""SELECT count(CASE WHEN sent_at IS NULL AND (kind<>'model_drift'
                           OR exists(SELECT 1 FROM reviews WHERE id=dataset AND status='approved'))
                           THEN 1 END) pending,count(sent_at) sent,
                           max(sent_at) last_sent FROM events""").fetchone())
        if op=="claim":
            db.execute("BEGIN IMMEDIATE")
            rows = list(db.execute("""SELECT * FROM events WHERE sent_at IS NULL AND
                       retry_after<=CURRENT_TIMESTAMP AND (kind<>'model_drift' OR exists(
                       SELECT 1 FROM reviews WHERE id=dataset AND status='approved')) ORDER BY id LIMIT 5"""))
            db.executemany("""UPDATE events SET attempts=attempts+1,
                             retry_after=datetime('now','+5 minutes') WHERE id=?""",[(r["id"],) for r in rows])
            return [dict(r) for r in rows]
        if op=="delivered":
            db.execute("UPDATE events SET sent_at=CURRENT_TIMESTAMP WHERE id=?",(payload["event"],))
            return {"updated":True}
        if op=="review":
            db.execute("BEGIN IMMEDIATE")
            row=db.execute("""SELECT row_count,coalesce(status,'pending') status
                            FROM imports i LEFT JOIN reviews r ON r.id=i.id WHERE i.id=?""",
                            (payload["id"],)).fetchone()
            kind=payload["status"]
            if not row or row["status"]!=payload["expected"] or row["status"]==kind:
                return {"updated":False}
            db.execute("""INSERT INTO reviews VALUES(?,?,CURRENT_TIMESTAMP,?)
                         ON CONFLICT(id) DO UPDATE SET status=excluded.status,
                         reviewed_at=excluded.reviewed_at,summary=excluded.summary""",
                       (payload["id"],kind,json.dumps(payload["summary"])))
            count=row["row_count"]
        elif op=="import":
            count=len(payload["rows"])
            result = db.execute("INSERT OR IGNORE INTO imports(id,filename,row_count,content) VALUES(?,?,?,?)",
                (payload["id"],payload["filename"],count,json.dumps(payload["rows"])))
            if not result.rowcount:
                return {"duplicate":True}
            kind="pending"
        else:
            raise ValueError(op)
        db.execute("INSERT INTO events(dataset,kind,samples,exceedances) VALUES(?,?,?,?)",
                   (payload["id"],kind,count,payload.get("exceedances",0)))
        return {"duplicate":False} if op=="import" else {"updated":True}


def with_acknowledgements(rows,pending=False):
    from assessment import VERSION
    if configured():
        dates = {(r["sample"],r["parameter"]):r["acknowledged_at"] for r in store("acks",version=VERSION)}
        for row in rows:
            key = (row.get("sample_id",row.get("reading_id")),row.get("parameter","fluoride"))
            if key in dates:
                row["acknowledged_at"] = dates[key]
    return [r for r in rows if not pending or not r["acknowledged_at"]]
