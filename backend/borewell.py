"""Reviewed borewell reports and deterministic tools for the report assistant."""
import csv
import hashlib
import io
import json
import re
import subprocess
import sys
import threading
from math import isfinite
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, Query
from pydantic import BaseModel, ConfigDict, Field, model_validator
from starlette.concurrency import run_in_threadpool

from admin import require_admin
from assessment import classify, LIMITS, VERSION
from borewell_store import store
from multi import UNITS

router = APIRouter(prefix="/api/admin/borewells", dependencies=[Depends(require_admin)])
MAX_FILE = 2 * 1024 * 1024
_extraction_slot = threading.Semaphore(1)
Parameter = Literal["pH", "NO3", "TDS", "chloride", "fluoride", "EC"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Source(Strict):
    name: str = Field(min_length=1, max_length=80, pattern=r".*\S.*")
    location: str = Field(min_length=1, max_length=160, pattern=r".*\S.*")


class Measurement(Strict):
    value: float | None = Field(default=None, ge=0, le=1e9)
    unit: str = Field(default="", max_length=24)
    qualifier: Literal["exact", "<", ">", "not_tested"] = "exact"
    evidence: str = Field(default="", max_length=240)


class Report(Strict):
    sampled_at: date
    laboratory: str = Field(min_length=1, max_length=120, pattern=r".*\S.*")
    filename: str = Field(default="manual entry", max_length=120)
    file_sha256: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    observations: dict[Parameter, Measurement] = Field(min_length=1, max_length=6)
    reviewed: Literal[True]

    @model_validator(mode="after")
    def validate_readings(self):
        if self.sampled_at > datetime.now(timezone.utc).date():
            raise ValueError("Future sample date")
        if not any(m.value is not None and m.qualifier != "not_tested" for m in self.observations.values()):
            raise ValueError("At least one measurement required")
        for parameter, m in self.observations.items():
            normalized(parameter, m.model_dump())
        return self


def normalized(parameter, measurement):
    value = measurement.get("value")
    if value is None or measurement.get("qualifier") == "not_tested":
        return None
    unit = measurement.get("unit", "").strip().replace("µ", "u").replace("μ", "u").lower()
    if parameter == "pH":
        factor = 1 if unit in ("unitless", "ph") else None
    elif parameter == "EC":
        factor = {"us/cm": 1, "ms/cm": 1000}.get(unit)
    else:
        factor = {"mg/l": 1, "ug/l": .001}.get(unit)
        if parameter == "NO3" and unit == "mg/l as n":
            factor = 62 / 14
    if factor is None:
        raise ValueError("Explicit supported unit required")
    value *= factor
    if classify(parameter, value, UNITS[parameter]) == "invalid":
        raise ValueError("Invalid measurement")
    return round(value, 8)


ALIASES = {"ph": "pH", "nitrate": "NO3", "no3": "NO3", "no₃": "NO3",
    "tds": "TDS", "total dissolved solids": "TDS", "chloride": "chloride",
    "fluoride": "fluoride", "ec": "EC", "electrical conductivity": "EC"}


def extract(raw, filename):
    observations, warnings = {}, []
    if filename.lower().endswith(".pdf"):
        if not raw.startswith(b"%PDF-"):
            raise HTTPException(422, "Invalid PDF signature")
        try:
            worker = subprocess.run([sys.executable, str(Path(__file__).with_name("report_pdf.py"))],
                input=raw, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=15, check=True)
            text = worker.stdout.decode("utf-8")
        except (OSError, subprocess.SubprocessError, UnicodeError):
            raise HTTPException(422, "PDF could not be read. Use a text PDF, CSV or manual entry.") from None
    else:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeError:
            raise HTTPException(422, "Use UTF-8 CSV or text") from None
    if len(text) > 80000:
        raise HTTPException(413, "Report text exceeds 80000 characters")
    candidates = []
    if filename.lower().endswith(".csv"):
        try:
            reader = csv.DictReader(io.StringIO(text), strict=True)
            if reader.fieldnames != ["parameter", "value", "unit"]:
                raise HTTPException(422, "CSV header must be parameter,value,unit")
            for row in reader:
                if None in row or any(v is None for v in row.values()):
                    raise HTTPException(422, "Invalid CSV columns")
                candidates.append((row["parameter"].strip(), row["value"].strip(), row["unit"].strip(), str(row)))
        except csv.Error:
            raise HTTPException(422, "Invalid CSV") from None
    else:
        # Only unambiguous single-result lines. Never guess which number is a result
        # when a PDF includes a second numeric column containing a reference limit.
        aliases = "|".join(re.escape(k) for k in sorted(ALIASES, key=len, reverse=True))
        pattern = re.compile(r"^\s*(?:\d+[.)]\s*)?(" + aliases +
            r")\s*[:|\t ]+\s*([<>]?\s*\d+(?:\.\d+)?)\s*(mg/L as N|mg/L|[uµμ]g/L|[uµμm]S/cm|unitless|pH)?\s*$", re.I)
        for line in text.splitlines():
            match = pattern.fullmatch(line)
            if match:
                candidates.append((*match.groups(), line))
        warnings.append("Only unambiguous result lines are suggested. Check the original report and enter missing values manually.")
    duplicates = set()
    for label, raw_value, unit, evidence in candidates:
        key = ALIASES.get(label.lower())
        if not key:
            warnings.append("Unsupported parameter: " + label[:50])
            continue
        if key in observations or key in duplicates:
            observations.pop(key, None)
            duplicates.add(key)
            continue
        value_match = re.fullmatch(r"([<>]?)\s*(\d+(?:\.\d+)?)", raw_value)
        if not value_match:
            warnings.append(key + ": unrecognised result; review manually")
            continue
        qualifier, number = value_match.groups()
        value = float(number)
        if not isfinite(value) or value > 1e9:
            warnings.append(key + ": value out of supported range; review manually")
            continue
        # pH is dimensionless; all other missing units must be explicitly reviewed.
        observations[key] = dict(value=value, unit=unit or ("unitless" if key == "pH" else ""),
                                 qualifier=qualifier or "exact", evidence=evidence[:240])
    warnings.extend(k + ": multiple results found; choose a single sample and enter manually" for k in sorted(duplicates))
    if not observations:
        warnings.append("No unambiguous measurements extracted. Scans/photos need manual transcription in this version.")
    return dict(observations=observations, warnings=warnings, text_preview=text[:8000],
                filename=filename, file_sha256=hashlib.sha256(raw).hexdigest(), requires_review=True)


@router.post("/extract")
async def preview(request: Request, filename: str = Query(max_length=120,
        pattern=r"^[\w][\w .()-]*\.(?:[pP][dD][fF]|[cC][sS][vV]|[tT][xX][tT])$")):
    raw = bytearray()
    async for block in request.stream():
        if len(raw) + len(block) > MAX_FILE:
            raise HTTPException(413, "Maximum report size is 2 MiB")
        raw.extend(block)
    if not raw:
        raise HTTPException(422, "Empty file")
    if not _extraction_slot.acquire(blocking=False):
        raise HTTPException(429, "A report is being extracted. Try again shortly.")
    try:
        return await run_in_threadpool(extract, bytes(raw), filename)
    finally:
        _extraction_slot.release()


@router.get("")
def sources():
    return store("sources")


@router.post("")
def add_source(body: Source):
    return store("source_add", source={**body.model_dump(), "id": str(uuid4()),
        "created_at": datetime.now(timezone.utc).isoformat()})


def require_source(source_id):
    source = next((s for s in store("sources") if s["id"] == str(source_id)), None)
    if not source:
        raise HTTPException(404, "Unknown borewell")
    return source


@router.get("/{source_id}/reports")
def history(source_id: UUID):
    require_source(source_id)
    return store("history", borewell_id=str(source_id))


def analyse(report, reports):
    previous = next(iter(sorted((r for r in reports if r["sampled_at"] < report["sampled_at"]),
        key=lambda r: r["sampled_at"], reverse=True)), None)
    findings = []
    for key in UNITS:
        current = report["observations"].get(key, {})
        old = previous["observations"].get(key, {}) if previous else {}
        value = normalized(key, current)
        old_value = normalized(key, old)
        exact = current.get("qualifier", "exact") == "exact"
        old_exact = old.get("qualifier", "exact") == "exact"
        status = classify(key, value, UNITS[key]) if exact or value is None else "qualified_result_review"
        delta = round(value - old_value, 8) if value is not None and old_value is not None and exact and old_exact else None
        findings.append(dict(parameter=key, value=value, unit=UNITS[key], qualifier=current.get("qualifier", "not_tested"),
            status=status, previous_value=old_value, previous_qualifier=old.get("qualifier", "not_tested"), delta=delta,
            previous_status=classify(key, old_value, UNITS[key]) if old_exact else "qualified_result_review",
            limits=LIMITS.get(key)))
    return dict(report_id=report["id"], sampled_at=report["sampled_at"],
        previous_report_id=previous["id"] if previous else None,
        previous_sampled_at=previous["sampled_at"] if previous else None,
        standard=VERSION, findings=findings, safety="unverified",
        unassessed=["arsenic", "microbiology", "other unreported parameters"],
        evidence_status="User-reviewed transcription; laboratory authenticity not independently verified",
        tools=["validate_units", "assess_measured_values", "retrieve_same_borewell_history", "compare_previous_sample"],
        warning="Selected-parameter screening, not a safety certificate or a future prediction. EC is informational. Conditional ceilings require absence of an alternate source; availability is unknown.")


@router.post("/{source_id}/reports")
def add_report(source_id: UUID, body: Report):
    require_source(source_id)
    report = {**body.model_dump(mode="json"), "id": str(uuid4()), "borewell_id": str(source_id),
              "created_at": datetime.now(timezone.utc).isoformat()}
    saved = store("report_add", report=report)
    if saved.get("error"):
        raise HTTPException(409, "A report already exists for this borewell and sample date. Review the existing record.")
    return dict(report=saved, analysis=analyse(saved, store("history", borewell_id=str(source_id))))


@router.get("/{source_id}/reports/{report_id}/analysis")
def report_analysis(source_id: UUID, report_id: UUID):
    require_source(source_id)
    reports = store("history", borewell_id=str(source_id))
    report = next((r for r in reports if r["id"] == str(report_id)), None)
    if not report:
        raise HTTPException(404, "Report not found for this borewell")
    return analyse(report, reports)
