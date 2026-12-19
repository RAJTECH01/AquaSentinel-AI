"""Approve an immutable import by publishing counts only, never raw station records."""
from collections import Counter, defaultdict
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict
from admin import require_admin
from assessment import classify, VERSION
from cloud import store
from multi import UNITS

router = APIRouter(prefix="/api")


def summary(rows):
    totals = Counter()
    annual = defaultdict(Counter)
    parameters = defaultdict(Counter)
    for row in rows:
        for key, unit in UNITS.items():
            status = classify(key,row.get(key),unit)
            totals[status] += 1
            annual[row["date"][:4]][status] += 1
            parameters[key][status] += 1
    return dict(standard=VERSION,stations=len({r["station"] for r in rows}),
                samples=len(rows),slots=sum(totals.values()),
                recorded=sum(totals.values())-totals.get("missing",0)-totals.get("invalid",0),
                status=dict(totals),annual=dict(annual),parameters=dict(parameters))


class Decision(BaseModel):
    model_config=ConfigDict(extra="forbid")
    status: Literal["approved","rejected"]
    expected: Literal["pending","approved","rejected"]


@router.post("/admin/datasets/{dataset_id}/review",dependencies=[Depends(require_admin)])
def review(dataset_id:str, decision:Decision):
    rows = store("read",id=dataset_id)
    if not rows:
        raise HTTPException(404,"Unknown import")
    report = summary(rows) if decision.status=="approved" else None
    result = store("review",id=dataset_id,status=decision.status,expected=decision.expected,
                   summary=report,exceedances=report["status"].get("outside_limit",0) if report else 0)
    if not result["updated"]:
        raise HTTPException(409,"Review changed. Refresh first.")
    return {"status":decision.status}


@router.get("/admin/datasets/{dataset_id}/preview",dependencies=[Depends(require_admin)])
def preview(dataset_id:str):
    rows=store("read",id=dataset_id)
    if not rows:
        raise HTTPException(404,"Unknown import")
    return summary(rows)


@router.get("/dashboard/uploads")
def approved(response:Response):
    response.headers["Cache-Control"]="no-store"
    return store("approved")


@router.get("/dashboard/uploads/{dataset_id}")
def published(dataset_id:str,response:Response):
    response.headers["Cache-Control"]="no-store"
    data=store("summary",id=dataset_id)
    if not data:
        raise HTTPException(404,"No published summary")
    return data
