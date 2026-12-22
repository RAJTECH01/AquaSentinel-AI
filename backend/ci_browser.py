"""Run browser regression tests against an isolated, synthetic, loopback-only API."""
from pathlib import Path
import hashlib
import os
import secrets
import sqlite3
import subprocess
import tempfile
import threading
import time

import uvicorn
from fastapi.staticfiles import StaticFiles

import json
import cloud
import borewell_store
import review
from quality import analyze
from drift_jobs import sweep
import intelligence
import prediction
import reports
import precompute
from main import app
from multi import UNITS


def fixture(db):
    db.executescript("""
        CREATE TABLE sources(id TEXT PRIMARY KEY,name TEXT,district TEXT);
        CREATE TABLE samples(id INTEGER PRIMARY KEY,source_id TEXT,collected_at TEXT,district TEXT,
                             latitude REAL,longitude REAL,raw_rows TEXT);
        CREATE TABLE measurements(sample_id INTEGER,parameter TEXT,value REAL,unit TEXT,
                                  qualifier TEXT,unit_status TEXT);
    """)
    for i in (1,2):
        station=f"TNGWOB1000{i}"
        db.execute("INSERT INTO sources VALUES(?,?,?)",(station,f"Fixture {i}","Chennai"))
        db.execute("INSERT INTO samples VALUES(?,?,?,?,?,?,?)",
                   (i,station,"2023-07-05","Chennai",13.004721,80.202221+(i-1)*.01,str(i)))
        for key,value in dict(EC=200,pH=7,TDS=90,NO3=30*i,chloride=50,fluoride=1).items():
            db.execute("INSERT INTO measurements VALUES(?,?,?,?,?,?)",
                       (i,key,value,UNITS[key],"recorded","assumed"))


if __name__=="__main__":
    if os.getenv("AQUA_SUPABASE_URL") or os.getenv("RENDER"):
        raise RuntimeError("Run browser tests against a local fixture only")
    fixture_key = secrets.token_urlsafe(24)
    os.environ["AQUA_ADMIN_SHA256"] = hashlib.sha256(fixture_key.encode()).hexdigest()
    frontend=Path(__file__).resolve().parent.parent/"frontend"
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/"state.sqlite3"
        db=sqlite3.connect(path)
        with db:
            fixture(db)
        db.close()
        prediction.STATE=intelligence.STATE=reports.STATE=path
        precompute.STATE=path
        precompute.prepare()
        cloud.LOCAL = Path(tmp)/"imports.db"
        borewell_store.LOCAL = Path(tmp)/"borewells.db"
        review.DATA = Path(tmp)
        rows = [dict(station=f"Demo-{i}", date="2024-01-01", latitude=12, longitude=78+i*.01,
                     EC=600, pH=7, TDS=200, NO3=100 if i==9 else i, chloride=20, fluoride=.5)
                for i in range(10)]
        for period in ["recent", "historical"]:
            view = analyze(rows, detail=period=="recent", source=period)
            view.update(last_sample="2024-01-01", districts=1)
            (Path(tmp)/f"quality-{period}.json").write_text(json.dumps(view))
        digest = "a"*64
        cloud.store("import", id=digest, filename="demo.csv", rows=rows)
        cloud.store("review", id=digest, status="approved", expected="pending",
                    summary=review.summary(rows), exceedances=1)
        assert sweep() == 1
        app.mount("/",StaticFiles(directory=frontend/"dist",html=True))
        port=5196
        server=uvicorn.Server(uvicorn.Config(app,host="127.0.0.1",port=port,lifespan="off"))
        thread=threading.Thread(target=server.run,daemon=True)
        thread.start()
        try:
            for _ in range(100):
                if server.started:
                    break
                time.sleep(.05)
            if not server.started:
                raise RuntimeError("Test server did not start")
            subprocess.run(["node","nearby-history.cjs",f"http://127.0.0.1:{port}"],
                           check=True,cwd=frontend,timeout=180,
                           env=dict(os.environ, AQUA_FIXTURE_LOGIN=fixture_key))
            subprocess.run(["node","borewell-test.cjs",f"http://127.0.0.1:{port}"],
                           check=True,cwd=frontend,timeout=120,
                           env=dict(os.environ, AQUA_FIXTURE_LOGIN=fixture_key))
        finally:
            server.should_exit=True
            thread.join(timeout=5)
