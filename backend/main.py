import json
import asyncio
from contextlib import asynccontextmanager, suppress
from notifications import router as notification_router, worker, enabled, wake
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.middleware.cors import CORSMiddleware

from feasibility import assess
from evidence import router as evidence_router
from cloud import configured
from cloud import with_acknowledgements
from storage import DATA, queue, seed, snapshot


@asynccontextmanager
async def lifespan(app):
    seed(json.loads((DATA / "pilot.json").read_text(encoding="utf8")))
    task = asyncio.create_task(worker()) if configured() or enabled() else None
    try:
        yield
    finally:
        if task:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task


class RequestLimit:
    """Enforce the JSON limit even when the transport does not declare a length."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if (scope["type"] != "http" or scope["method"] != "POST"
                or scope["path"] in ("/api/admin/datasets", "/api/admin/borewells/extract")):
            # CSV has its own streaming limit in datasets.upload.
            return await self.app(scope, receive, send)
        limit = 32 * 1024
        length = Request(scope).headers.get("content-length")
        if length is not None and (not length.isascii() or not length.isdecimal()
                                   or len(length) > 10 or int(length) > limit):
            error = JSONResponse({"detail": "Request too large"}, status_code=413)
            return await error(scope, receive, send)

        remaining = limit

        async def bounded_receive():
            nonlocal remaining
            message = await receive()
            remaining -= len(message.get("body", b""))
            if remaining < 0:
                raise HTTPException(413, "Request too large")
            return message

        await self.app(scope, bounded_receive, send)


app = FastAPI(title="AquaSentinel: Intelligent Borewell Assessment and Source Comparison", lifespan=lifespan)
app.add_middleware(RequestLimit)
app.add_middleware(GZipMiddleware,minimum_size=1500,compresslevel=4)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173","http://127.0.0.1:5173","https://aquasentinel-rajtech01.onrender.com"],allow_methods=["GET","POST"],allow_headers=["Authorization","Content-Type"])


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    if request.url.path == "/api/reports/quality/export":
        return JSONResponse({"detail":"Invalid quality export filters"},status_code=422)
    if request.url.path.startswith("/api/admin/"):
        # Never echo invalid credentials or private upload metadata in error details.
        return JSONResponse({"detail":"Invalid admin request"},status_code=422)
    return await request_validation_exception_handler(request,exc)


@app.get("/api/readings")
def readings():
    return snapshot()


@app.get("/api/ml/feasibility")
def feasibility():
    return assess(snapshot()["readings"])


@app.get("/api/alerts")
def alerts(category: Literal["exceedance", "review"] | None = None, pending: bool = False):
    return with_acknowledgements(queue(category), pending)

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



@app.get("/api/alerts/measured")
def measured(parameter: Literal["pH","NO3","TDS","chloride","fluoride","EC"] | None = None,
             pending: bool = False):
    from measured_alerts import alerts as measured_queue
    require_import()
    return measured_queue(parameter, pending)

from pydantic import BaseModel, ConfigDict, Field


class Observation(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, strict=True)
    value: float | None = Field(ge=0)
    unit: str = Field(max_length=24)


@app.post("/api/assessments")
def screen_sample(values: dict[Literal["pH","NO3","TDS","chloride","fluoride","EC"], Observation]):
    if not any(v.value is not None for v in values.values()):
        raise HTTPException(422, "Enter at least one measured value")
    rows = [dict(parameter=k, **v.model_dump(), unit_status="user supplied") for k,v in values.items()]
    result = evaluate(rows)
    result["warning"] = "Unverified user inputs. Check units and pH measurement conditions. No safety certification."
    if any(v["status"]=="invalid" for v in result["results"].values()):
        raise HTTPException(422, "Check units and physical ranges")
    return result



from fastapi import Query


@app.get("/api/sources/compare")
def compare_sources(lat: float = Query(ge=-90, le=90), lon: float = Query(ge=-180, le=180),
                    year: int = Query(2023, ge=2020, le=2023),
                    radius_km: float = Query(25, gt=0, le=500), limit: int = Query(10, ge=1, le=105)):
    from ranking import compare
    require_import()
    return compare(lat, lon, year, radius_km, limit)

from admin import router as admin_router
from reports import router as report_router

from datasets import router as dataset_router
from prediction import router as prediction_router
from review import router as review_router
app.include_router(review_router)
app.include_router(evidence_router)
app.include_router(notification_router)


@app.middleware("http")
async def notify_after_commit(request,call_next):
    path = request.url.path
    private = path.startswith(("/api/admin/", "/api/reports/"))
    private = private or path in ("/api/state/sources/compare", "/api/sources/compare")
    response = await call_next(request)
    response.headers["X-Content-Type-Options"]="nosniff"
    response.headers["X-Frame-Options"]="DENY"
    response.headers["Referrer-Policy"]="no-referrer"
    if private or request.method=="POST" or response.status_code>=400:
        response.headers["Cache-Control"]="no-store"
    if (request.method=="POST" and response.status_code==200 and
            request.url.path.startswith("/api/admin/datasets") and
            request.query_params.get("preview","").lower() not in ("true","1")):
        wake.set()
    return response

app.include_router(dataset_router)
app.include_router(prediction_router)
app.include_router(admin_router)
app.include_router(report_router)

from borewell import router as borewell_router
import report_agent  # Register explanation routes before including the shared router.
app.include_router(borewell_router)

from quality_reports import router as quality_report_router
app.include_router(quality_report_router)


@app.get("/healthz")
def health():
    from state_db import STATE
    if not STATE.is_file() or not get_rows("SELECT 1 FROM samples LIMIT 1",path=STATE):
        raise HTTPException(503, "Data unavailable")
    import os
    return {"status": "ok", "service": "aquasentinel-api",
            "revision": os.getenv("RENDER_GIT_COMMIT", "local")[:12]}


from intelligence import router as intelligence_router
app.include_router(intelligence_router)
