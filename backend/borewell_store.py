"""Private report history; never falls back to ephemeral storage on Render."""
import json
import os
import sqlite3
from contextlib import closing
from urllib.request import Request, urlopen
from urllib.error import URLError

from fastapi import HTTPException
from cloud import configured
from storage import DATA, connect

LOCAL = DATA / "borewell.sqlite3"


def store(op, **payload):
    if configured():
        try:
            base = os.environ["AQUA_SUPABASE_URL"].rstrip("/")
            if not base.startswith("https://"):
                raise ValueError
            request = Request(base + "/rest/v1/rpc/aqua_borewell_store",
                data=json.dumps(dict(op=op, payload=payload), allow_nan=False).encode(),
                headers={"apikey": os.environ["AQUA_SUPABASE_KEY"],
                         "x-aqua-token": os.environ["AQUA_STORE_TOKEN"],
                         "Content-Type": "application/json"})
            with urlopen(request, timeout=15) as response:
                return json.load(response)
        except (KeyError, ValueError, URLError, OSError):
            raise HTTPException(503, "Private borewell storage unavailable. Check the report migration.") from None
    LOCAL.parent.mkdir(parents=True, exist_ok=True)
    with closing(connect(LOCAL)) as db, db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS borewells(id TEXT PRIMARY KEY, content TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS borewell_reports(
              id TEXT PRIMARY KEY, borewell_id TEXT NOT NULL REFERENCES borewells(id),
              sampled_at TEXT NOT NULL, content TEXT NOT NULL,
              UNIQUE(borewell_id,sampled_at));
        """)
        if op == "sources":
            return [json.loads(r[0]) for r in db.execute("SELECT content FROM borewells ORDER BY rowid DESC")]
        if op == "source_add":
            source = payload["source"]
            db.execute("INSERT INTO borewells VALUES(?,?)", (source["id"], json.dumps(source)))
            return source
        if op == "history":
            return [json.loads(r[0]) for r in db.execute(
                "SELECT content FROM borewell_reports WHERE borewell_id=? ORDER BY sampled_at DESC",
                (payload["borewell_id"],))]
        if op == "report_add":
            report = payload["report"]
            if not db.execute("SELECT 1 FROM borewells WHERE id=?", (report["borewell_id"],)).fetchone():
                return {"error": "source_not_found"}
            try:
                db.execute("INSERT INTO borewell_reports VALUES(?,?,?,?)", (
                    report["id"], report["borewell_id"], report["sampled_at"], json.dumps(report)))
            except sqlite3.IntegrityError:
                return {"error": "duplicate_date"}
            return report
        raise ValueError("Unknown borewell operation")
