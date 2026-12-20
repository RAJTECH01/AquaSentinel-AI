"""Curated municipal sample evidence. Never join the catalog to monitoring wells."""
from datetime import date
from functools import lru_cache
import json
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query

router = APIRouter(prefix="/api/public-evidence")
CATALOG = Path(__file__).with_name("public-source-evidence.json")
LAB_DIRECTORY = "https://ejalshakti.gov.in/WQMIS/Main/lab_parameterlist?st_id=29"
LAB_LOCATOR = "https://ejalshakti.gov.in/WQMIS/Main/location_lab"
REPORT_LOCATOR = "https://ejalshakti.gov.in/WQMIS/Report/Labtesting_source_deleivery"
HISTORICAL_DAYS = 365  # Display convention only, not an authority's retesting interval.
UNITS = {
    "pH": "", "TDS": "mg/L", "EC": "µS/cm", "NO3": "mg/L", "chloride": "mg/L",
    "fluoride": "mg/L", "fecal_coliform": "/100 mL", "ecoli": "/100 mL", "arsenic": "mg/L",
}


@lru_cache(maxsize=1)
def catalog():
    return json.loads(CATALOG.read_text(encoding="utf-8"))


def format_source(source, reports, today):
    record = dict(source)
    report = reports[record.pop("report")]
    values = record.pop("values")
    latest_evidence_date = date.fromisoformat(record["collected_on"] or record["tested_on"])
    return dict(
        **record, report={**report, "url": report["url"] + f"#page={source['page']}"},
        evidence_status="historical" if (today - latest_evidence_date).days > HISTORICAL_DAYS else "dated",
        access_status="unverified", safety_status="unverified",
        results=[dict(parameter=key,value=value,unit=UNITS[key]) for key,value in values.items()],
        evidence_gaps=[key for key in ("ecoli","arsenic","fecal_coliform") if key not in values],
    )


@router.get("")
def list_evidence(district: str | None = Query(None, max_length=80)):
    data = catalog()
    today = date.today()
    district_key = district.strip().casefold() if district else ""
    if district_key in ("viluppuram", "vizhuppuram"):
        district_key = "villupuram"
    def matches(row):
        return not district_key or row["district"].casefold() == district_key
    return dict(
        reviewed_on=data["reviewed_on"],
        sources=[format_source(r, data["reports"], today) for r in data["sources"] if matches(r)],
        labs=[r for r in data["labs"] if matches(r)],
        lab_directory=LAB_DIRECTORY, lab_locator=LAB_LOCATOR, report_locator=REPORT_LOCATOR,
    )


@router.get("/{source_id}")
def exact_source(source_id: str):
    data = catalog()
    source = next((r for r in data["sources"] if r["id"] == source_id), None)
    if source is None:
        raise HTTPException(404, "No verified report for this source identifier")
    return format_source(source, data["reports"], date.today())
