import json
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from feasibility import assess
from storage import DATA, queue, seed, snapshot


@asynccontextmanager
async def lifespan(app):
    seed(json.loads((DATA / "pilot.json").read_text(encoding="utf8")))
    yield


app = FastAPI(title="AquaSentinel historical monitoring", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173","http://127.0.0.1:5173"],allow_methods=["GET"])


@app.get("/api/readings")
def readings():
    return snapshot()


@app.get("/api/ml/feasibility")
def feasibility():
    return assess(snapshot()["readings"])


@app.get("/api/alerts")
def alerts(category: Literal["exceedance", "review"] | None = None, pending: bool = False):
    return queue(category, pending)

from fastapi import HTTPException
from multi import get_rows
from assessment import evaluate


def require_import():
    if not get_rows("SELECT name FROM sqlite_master WHERE type='table' AND name='measurements'"):
        raise HTTPException(503, "Run python multi.py after building the pilot")


@app.get("/api/sources")
def sources():
    require_import()
    return get_rows("SELECT * FROM sources ORDER BY id")


@app.get("/api/sources/{source_id}/samples")
def history(source_id: str):
    require_import()
    rows = get_rows("SELECT * FROM samples WHERE source_id=? ORDER BY collected_at DESC", (source_id,))
    if not rows:
        raise HTTPException(404, "Unknown station")
    return rows


@app.get("/api/assessments/{sample_id}")
def assessment(sample_id: int):
    require_import()
    samples = get_rows("""SELECT a.*,s.source,s.sha256 FROM samples a
                          JOIN snapshot s ON s.id=a.dataset_id WHERE a.id=?""", (sample_id,))
    if not samples:
        raise HTTPException(404, "Unknown sample")
    return {"sample": samples[0], **evaluate(get_rows("SELECT * FROM measurements WHERE sample_id=?", (sample_id,)))}

