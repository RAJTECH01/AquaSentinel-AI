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
        if op=="history":
            return [dict(r) for r in db.execute(
                "SELECT id,filename,row_count,created_at FROM imports ORDER BY rowid DESC LIMIT 100")]
        if op=="read":
            row = db.execute("SELECT content FROM imports WHERE id=?",(payload["id"],)).fetchone()
            return json.loads(row[0]) if row else []
        if op!="import":
            raise ValueError(op)
        result = db.execute("INSERT OR IGNORE INTO imports(id,filename,row_count,content) VALUES(?,?,?,?)",
            (payload["id"],payload["filename"],len(payload["rows"]),json.dumps(payload["rows"])))
        return {"duplicate":not result.rowcount}


def with_acknowledgements(rows,pending=False):
    from assessment import VERSION
    if configured():
        dates = {(r["sample"],r["parameter"]):r["acknowledged_at"] for r in store("acks",version=VERSION)}
        for row in rows:
            key = (row.get("sample_id",row.get("reading_id")),row.get("parameter","fluoride"))
            if key in dates:
                row["acknowledged_at"] = dates[key]
    return [r for r in rows if not pending or not r["acknowledged_at"]]
