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
