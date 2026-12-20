from contextlib import closing
from functools import lru_cache
from storage import connect
import csv
import json
import io
from collections import Counter, defaultdict
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.responses import JSONResponse
from admin import require_admin
from assessment import VERSION, classify
from multi import get_rows
from state_db import STATE, SHA
from ranking import compare

router = APIRouter(prefix="/api")
NOTICE = "Historical measurements only. Units assumed. No arsenic or microbiology. Safety unverified."


def ready():
    if not STATE.exists():
        raise HTTPException(503,"Run python state_db.py")


def filters(year:int|None=Query(None,ge=2020,le=2023), district:str|None=Query(None,max_length=80),
            parameter:Literal["NO3","pH","TDS","EC","fluoride","chloride"]|None=None,
            station:str|None=Query(None,max_length=60)):
    ready()
    return dict(year=year,district=district,parameter=parameter,station=station)


def records(f):
    clauses, args = [], []
    for key, col in [("year","substr(collected_at,1,4)"),("district","s.district"),
                     ("parameter","m.parameter"),("station","s.source_id")]:
        if f[key] is not None:
            clauses.append(col+"=? COLLATE NOCASE")
            args.append(str(f[key]))
    sql = ("""SELECT s.source_id,s.district,s.collected_at,s.id,s.raw_rows,
        m.parameter,m.value,m.unit,m.unit_status,m.qualifier
        FROM samples s JOIN measurements m ON s.id=m.sample_id WHERE """
        + (" AND ".join(clauses) or "1")+" ORDER BY s.source_id,s.collected_at,m.parameter")
    with closing(connect(STATE)) as db:
        for record in db.execute(sql,args):
            r = dict(record)
            r["status"] = classify(r["parameter"],r["value"],r["unit"]) if r["qualifier"]=="recorded" else r["qualifier"]
            yield r


def summary(rows,f):
    counts, annual = defaultdict(Counter),defaultdict(Counter)
    sites, samples, status = set(),set(),Counter()
    slots = recorded = 0
    for r in rows:
        sites.add(r["source_id"])
        samples.add(r["id"])
        status[r["status"]] += 1
        slots += 1
        recorded += r["qualifier"]=="recorded"
        counts[r["parameter"]][r["status"]] += 1
        annual[r["collected_at"][:4]][r["status"]] += 1
    return dict(filters=f,stations=len(sites),samples=len(samples),slots=slots,
                recorded=recorded,status=status,parameters=dict(counts),
                annual=dict(annual),standard=VERSION,sha256=SHA,warning=NOTICE)


def precomputed(path, key):
    with closing(connect(path)) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='public_cache'").fetchone():
            return None
        row=db.execute("SELECT body FROM public_cache WHERE key=? AND standard=? AND snapshot=?",
                       (key, VERSION, SHA)).fetchone()
        return row[0] if row else None


@lru_cache(maxsize=64)
def cached_dashboard(path, revision, options):
    f = dict(options)
    if all(v is None for v in f.values()):
        body=precomputed(path,"dashboard")
        if body is not None:
            return json.loads(body)
    return summary(records(f),f)


@router.get("/dashboard")
def dashboard(f=Depends(filters)):
    return cached_dashboard(STATE,STATE.stat().st_mtime_ns,tuple(f.items()))


@lru_cache(maxsize=8)
def source_list(path, revision, district):
    rows = get_rows("SELECT * FROM sources WHERE ? IS NULL OR district=? COLLATE NOCASE ORDER BY id",
                    (district, district), path)
    return JSONResponse(rows).body


@router.get("/state/sources")
def sources(district: str | None = Query(None, max_length=80)):
    ready()
    body = source_list(STATE, STATE.stat().st_mtime_ns, district)
    return Response(body, media_type="application/json")


@router.get("/state/sources/compare")
def compare_state(lat:float=Query(ge=-90,le=90), lon:float=Query(ge=-180,le=180),
                  year:int=Query(2023,ge=2020,le=2023),radius_km:float=Query(25,gt=0,le=500),
                  limit:int=Query(10,ge=1,le=100)):
    ready()
    return compare(lat,lon,year,radius_km,limit,STATE)


def csv_bytes(rows):
    out=io.StringIO(newline="")
    writer=csv.writer(out)
    writer.writerow("source_id district collected_at id raw_rows parameter value unit unit_status qualifier status sha256 standard".split())
    for r in rows:
        writer.writerow([("'"+v if isinstance(v,str) and v.lstrip().startswith(("=","+","-","@")) else v)
                         for v in r.values()]+[SHA,VERSION])
    return out.getvalue().encode("utf-8-sig")


def pdf_bytes(s):
    from reportlab.pdfgen.canvas import Canvas
    buf=io.BytesIO()
    c=Canvas(buf,pagesize=(595,842))
    c.setTitle("AquaSentinel | Historical monitoring")
    def label(x,y,text,size=10,bold=False,color="#18364b"):
        c.setFillColor(color)
        c.setFont("Helvetica-Bold" if bold else "Helvetica",size)
        c.drawString(x,y,str(text))
    label(38,790,"AQUASENTINEL    /    TAMIL NADU     +     2020 - 2023",11,True,"#00776c")
    label(38,747,"Groundwater monitoring",26,True)
    label(38,718,"   /   ".join(k.title()+" "+str(v or "All") for k,v in s["filters"].items() if v is not None)[:90] or "All districts, stations and parameters",9)
    for i,k in enumerate(["stations","samples","recorded","slots"]):
        x=38+131*i
        label(x,660,f"{s[k]:,}",21,True,"#00776c")
        label(x,642,k.upper(),9,True)
    keys=["within_acceptable","above_acceptable_conditional_range","outside_limit","informational"]
    def table(y,title,data):
        label(38,y,title,15,True)
        for i,h in enumerate(["Group","Within","Review","Outside","Info","Gaps"]):
            label(38+i*89,y-26,h,10,True)
        for j,(k,v) in enumerate(sorted(data.items())):
            yy=y-51-22*j
            for i,item in enumerate([k]+[v.get(t,0) for t in keys]+[sum(v.values())-sum(v.get(t,0) for t in keys)]):
                label(38+i*89,yy,item)
        if not data:
            label(38,y-51,"No matching records")
    table(585,"Measurements by parameter",s["parameters"])
    table(375,"Measurements by year",s["annual"])
    for i,line in enumerate([VERSION,"Review means above acceptable but within the conditional ceiling.",
        "Conditional limits apply only without an alternate source. EC is informational.",
        "Gaps include missing, conflicting or invalid values. Slots include gaps.",NOTICE,
        "NWDP Tamil Nadu groundwater monitoring   /   SHA-256",SHA]):
        label(38,170-i*17,line,9,i==4)
    c.save()
    return buf.getvalue()


@router.get("/reports/export")
def export(format:Literal["pdf","csv"],token=Depends(require_admin),f=Depends(filters)):
    body = pdf_bytes(dashboard(f)) if format == "pdf" else csv_bytes(records(f))
    return Response(body,media_type="application/pdf" if format=="pdf" else "text/csv",
                    headers={"Content-Disposition":"attachment; filename=aquasentinel."+format,"Cache-Control":"no-store"})

