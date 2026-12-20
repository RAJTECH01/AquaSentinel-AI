"""Admin exports of the same cohort and visit filters as the Data quality screen."""
import csv
from collections import Counter
from datetime import datetime, timezone
from html import escape
import io
import json
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field

from admin import require_admin
from assessment import VERSION
from multi import UNITS
from quality import analyze
import review

router = APIRouter(prefix="/api/reports/quality", dependencies=[Depends(require_admin)])

View = Literal["all","outside","conditional","outliers","gaps","compare"]
Parameter = Literal["EC","pH","TDS","NO3","chloride","fluoride"]
VIEWS = dict(all="All samples", outside="Exceedances", conditional="Conditional reviews",
             outliers="Statistical outliers", gaps="Missing or invalid", compare="Compare stations")
FLAGS = ("outside", "conditional", "outliers", "gaps")

class ExportFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")
    format: Literal["pdf","csv"]
    dataset: str = Field(pattern=r"^(recent|[a-f0-9]{64})$")
    view: View = "all"
    parameter: Parameter | None = None
    search: str = Field("", max_length=120)


def select_visits(visits, view, parameter, search):
    needle = search.strip().lower()
    matching = [
        row for row in visits
        if needle in " ".join(str(row.get(key) or "") for key in ("station","district","date")).lower()
    ]
    if view == "compare":
        latest = {}
        for row in matching:
            station = row["station"]
            if station not in latest or latest[station]["date"] < row["date"]:
                latest[station] = row
        matching = [row for row in latest.values() if all(k == "EC" for k in row["gaps"])]
        return sorted(matching, key=lambda row: (len(row["outside"]),len(row["conditional"]),
                    -int(row["date"].replace("-","")),row["station"]))
    if view == "all":
        matching = [row for row in matching if not parameter or row["values"].get(parameter) is not None]
    else:
        matching = [row for row in matching
                    if (parameter in row[view] if parameter else bool(row[view]))]
    return sorted(matching, key=lambda row: row["date"], reverse=True)


def csv_bytes(rows, provenance, view, parameter, search, generated_at):
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow([
        "station", "district", "sample_date", "latitude", "longitude",
        "EC_uS_cm", "pH", "TDS_mg_L", "NO3_mg_L", "chloride_mg_L", "fluoride_mg_L",
        "outside_limits", "conditional_reviews", "iqr_outliers", "gaps",
        "cohort", "dataset_reference", "unit_status", "standard", "generated_at",
        "view_filter", "parameter_filter", "search_filter",
    ])

    def safe(value):
        return "'" + value if isinstance(value,str) and value.lstrip().startswith(("=","+","-","@")) else value

    for row in rows:
        cells = [
            row["station"], row.get("district"), row["date"], row["lat"], row["lon"],
            *(row["values"].get(key) for key in UNITS),
            *(" ".join(row[flag]) for flag in FLAGS),
            provenance["label"], provenance["reference"], provenance["units"], VERSION, generated_at,
            view, parameter, search,
        ]
        writer.writerow(safe(cell) for cell in cells)
    return buffer.getvalue().encode("utf-8-sig")


def pdf_bytes(rows, provenance, view, parameter, search, generated_at):
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, title="AquaSentinel | Data quality report",
                            leftMargin=45,rightMargin=45,topMargin=48,bottomMargin=48)
    styles = getSampleStyleSheet()
    counts = {flag: Counter(key for row in rows for key in row[flag]) for flag in FLAGS}
    details = [
        Paragraph("AquaSentinel | Data quality report", styles["Title"]),
        Paragraph(escape(provenance["label"]), styles["Heading2"]),
        Paragraph(f"{len(rows):,} matching samples from {len({r['station'] for r in rows}):,} stations", styles["Heading3"]),
    ]
    search_label = search if all(ch.isprintable() and ord(ch) < 256 for ch in search) else "Applied (text in CSV)"
    filters = f"View: {VIEWS[view]} · Parameter filter: {parameter or 'All'} · Search: {search_label or 'None'}"
    details.append(Paragraph(escape(filters),styles["BodyText"]))
    if rows:
        first, last = min(r["date"] for r in rows), max(r["date"] for r in rows)
        details.append(Paragraph(f"Matching sample dates: {first} to {last}",styles["BodyText"]))
    details.append(Spacer(1,14))
    summary = [["Parameter","Unit","Recorded","Outside","Review","IQR flags","Gaps"]]
    for key, unit in UNITS.items():
        summary.append([
            key, unit, len(rows)-counts["gaps"][key],
            *(counts[flag][key] for flag in FLAGS),
        ])
    table = Table(summary, colWidths=[76,54,70,62,62,67,62], repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND",(0,0),(-1,0),colors.HexColor("#003b5c")),
        ("TEXTCOLOR",(0,0),(-1,0),colors.white),
        ("FONTNAME",(0,0),(-1,0),"Helvetica-Bold"),
        ("ROWBACKGROUNDS",(0,1),(-1,-1),[colors.HexColor("#eef7fa"),colors.white]),
        ("ALIGN",(2,1),(-1,-1),"RIGHT"),
        ("TOPPADDING",(0,0),(-1,-1),8), ("BOTTOMPADDING",(0,0),(-1,-1),8),
    ]))
    details.extend([table, Spacer(1,14)])
    for line in (
        "One sample may contain several flagged readings. IQR flags are calculated on the full cohort.",
        "Review covers results above an acceptable limit and within the conditional ceiling.",
        "Historical or submitted measurements. Water safety is unverified.",
        f"Units: {provenance['units']}. Rule set: {VERSION}.",
        f"Dataset reference: {provenance['reference']}. Generated at {generated_at}.",
    ):
        details.extend([Paragraph(escape(line),styles["BodyText"]),Spacer(1,5)])
    doc.build(details)
    return buffer.getvalue()


@router.post("/export")
def export_quality(filters: ExportFilters):
    dataset, view = filters.dataset, filters.view
    parameter = None if view == "compare" else filters.parameter
    if dataset == "recent":
        report = json.loads(review.government_quality_path("recent").read_text(encoding="utf-8"))
        provenance = dict(label="NWDP Tamil Nadu government cohort 2024-25",
                          reference=report.get("sha256") or "2024-25 quality snapshot",
                          units="Assumed units in the state source")
    else:
        report = analyze(review.approved_rows(dataset),detail=True)
        provenance = dict(label="Admin approved upload", reference=dataset,
                          units="Uploader-declared CSV units")
    if "visits" not in report:
        raise HTTPException(503, "Sample-level report unavailable")
    rows = select_visits(report["visits"],view,parameter,filters.search)
    args = rows,provenance,view,parameter,filters.search,datetime.now(timezone.utc).isoformat(timespec="seconds")
    body = pdf_bytes(*args) if filters.format == "pdf" else csv_bytes(*args)
    # Recheck after rendering so requests racing with withdrawal fail closed.
    if dataset != "recent":
        review.require_approved(dataset)
    return Response(
        body,
        media_type="application/pdf" if filters.format == "pdf" else "text/csv",
        headers={
            "Content-Disposition":f'attachment; filename="aquasentinel-quality.{filters.format}"',
            "Cache-Control":"no-store",
        },
    )
