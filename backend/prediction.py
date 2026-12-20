"""Portable inference from a reviewed numeric tree export. Never load user models."""
import json
from typing import Literal
from explain import extended, explain, branch
import math
import statistics
from functools import lru_cache
from pathlib import Path
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, ConfigDict
from multi import FIELDS, get_rows
from state_db import STATE
from phase9 import ensemble, sigmoid
from drift_jobs import heartbeat

router = APIRouter()
ARTIFACT = Path(__file__).with_name("nitrate-v3.json")


def visits(station=None):
    columns = ",".join(f"max(case when parameter='{k}' then value end) as {k}" for k in FIELDS)
    where = "WHERE s.source_id=?" if station else ""
    return get_rows(f"""SELECT s.source_id station, collected_at date,latitude,longitude,{columns}
        FROM samples s JOIN measurements m ON s.id=m.sample_id {where}
        GROUP BY s.id ORDER BY station,date""", (station,) if station else (), path=STATE)


def features(rows):
    last = rows[-1]
    h = [r["NO3"] for r in rows if r["NO3"] is not None]
    return [last[k] for k in FIELDS] + [
        int(last["date"][5:7]), len(h), statistics.mean(h), statistics.median(h),
        statistics.mean(x > 45 for x in h), statistics.mean(h[-3:]),
        h[-1]-h[-2] if len(h)>1 else None, last["latitude"], last["longitude"],
        min(h), max(h), statistics.pstdev(h)]


def score(model, vector):
    total = model["bias"]
    for tree in model["trees"]:
        node = tree[0]
        while len(node)>1:
            node = tree[branch(node,vector)]
        total += node[0]
    return 1/(1+math.exp(-total))


@lru_cache
def artifact(version="v3"):
    if version not in ("v3", "v4", "v5"):
        raise ValueError("Unknown model")
    path = ARTIFACT.with_name(f"nitrate-{version}.json")
    if not path.exists():
        raise HTTPException(503, "Research model unavailable")
    data = json.loads(path.read_text())
    if version=="v3":
        data["means"] = json.loads(path.with_name("means-v3.json").read_text())
    return data


@router.get("/api/ml/validation")
def validation(model: Literal["v4", "v5"] = "v4"):
    return json.loads(ARTIFACT.with_name(f"evaluation-{model}.json").read_text())


@router.get("/api/ml/external-validation")
def external_validation():
    return json.loads(ARTIFACT.with_name("external-v5.json").read_text())


@router.get("/api/ml/drift")
def drift_report():
    report = validation("v5")
    return dict(version=report["version"], sha256=report["sha256"], windows=report["drift"], automatic=heartbeat())


class Station(BaseModel):
    model_config = ConfigDict(extra="forbid")
    model: Literal["v3","v4","v5"] = "v3"
    station: str = Field(min_length=1,max_length=100,pattern=r"\S")


@router.post("/api/predictions")
def predict(body: Station):
    rows = visits(body.station.strip())
    if not rows:
        raise HTTPException(404, "Unknown station")
    if rows[-1]["NO3"] is None:
        raise HTTPException(422, "Latest nitrate missing or conflicting")
    model = artifact(body.model)
    vector = features(rows)
    if body.model in ("v4","v5"):
        vector = extended(vector,rows)
    if body.model == "v5":
        info = ensemble(model, vector)
        value = sigmoid(info["raw_score"])
        result = {"probability": value, "calibration": "Platt (2022-23 rolling predictions)"}
        warning = "Retrospective calibrated estimate. No current water or safety assessment."
    else:
        info = explain(model,vector)
        value = score(model,vector)
        result = {}
        warning = "Historical experiment, uncalibrated score. No current water or safety assessment."
    return dict(station=rows[-1]["station"], as_of=rows[-1]["date"], measured_no3=rows[-1]["NO3"],
                explanation=info,version=model["version"], score=value, cutoff=model["cutoff"],
                predicted_exceedance=value>=model["cutoff"], research_only=True,
                target="Next sampled visit NO3 > 45 mg/L (assumed units)",
                warning=warning, **result)
