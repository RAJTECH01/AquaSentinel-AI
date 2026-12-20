"""Approve an immutable import by publishing counts only, never raw station records."""
from collections import Counter, defaultdict
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict
from admin import require_admin
from assessment import classify, VERSION
from cloud import store
from drift_jobs import VERSION as MONITOR_VERSION
from multi import DATA, UNITS
from quality import analyze
from fastapi.responses import FileResponse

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
    return dict(quality=analyze(rows),standard=VERSION,stations=len({r["station"] for r in rows}),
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
    if "quality" not in data:
        # Legacy approvals authorized only the originally reviewed summary.
        return dict(data, legacy_summary=True)
    return data

def government_quality_path(period):
    path = DATA / f"quality-{period}.json"
    if not path.is_file():
        raise HTTPException(503, "Build the government quality views first")
    return path


@router.get("/quality")
def government_quality(period: Literal["recent", "historical"] = "recent"):
    return FileResponse(government_quality_path(period), media_type="application/json",
                        headers={"Cache-Control":"no-cache"})


def require_approved(dataset_id):
    if not store("summary", id=dataset_id):
        raise HTTPException(404, "Approved dataset required")


def approved_rows(dataset_id):
    require_approved(dataset_id)
    rows = store("read", id=dataset_id)
    if not rows:
        raise HTTPException(404, "Approved dataset required")
    require_approved(dataset_id)
    return rows


@router.get("/admin/datasets/{dataset_id}/quality", dependencies=[Depends(require_admin)])
def approved_analysis(dataset_id: str):
    # An approved upload publishes counts. Its readings require admin access.
    rows = approved_rows(dataset_id)
    from drift import upload_monitor
    saved = store("drift_run", id=dataset_id, version=MONITOR_VERSION)
    report = saved["report"] if saved else upload_monitor(rows)
    return dict(analyze(rows, detail=True), monitoring=report,
                automatic=dict(checked_at=saved["checked_at"], email=saved["email"]) if saved else None)
