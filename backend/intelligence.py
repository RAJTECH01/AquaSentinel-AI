"""Statewide historical monitoring. Stream the immutable index, keep pilot IDs separate."""
import json
from collections import Counter, defaultdict
from functools import lru_cache
from threading import Lock
from fastapi.responses import JSONResponse, Response
from contextlib import closing
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query

from admin import require_admin
from assessment import VERSION, classify
from cloud import configured, store
from reports import filters, ready, precomputed
from state_db import STATE, SHA
from storage import connect

router = APIRouter(prefix="/api")
RULE = f"state:{SHA}:{VERSION}"
CATEGORIES = {"outside_limit":"exceedance","above_acceptable_conditional_range":"review"}
PRIORITY = {"outside_limit":4,"above_acceptable_conditional_range":3,"missing":2,
            "conflict":2,"invalid":2,"within_acceptable":1,"informational":0}


def readings(f, sample=None):
    columns = dict(year="substr(s.collected_at,1,4)",district="s.district",
                   parameter="m.parameter",station="s.source_id",sample="s.id")
    params = {k:str(v) for k,v in dict(f,sample=sample).items() if v is not None}
    conditions = [columns[k]+"=:"+k+" COLLATE NOCASE" for k in params]
    sql = """SELECT s.id,s.source_id,s.collected_at,s.district,s.latitude,s.longitude,
                    m.parameter,m.value,m.unit,m.qualifier
             FROM samples s JOIN measurements m ON s.id=m.sample_id WHERE """
    with closing(connect(STATE)) as db:
        for r in db.execute(sql+(" AND ".join(conditions) or "1"),params):
            status = classify(r["parameter"],r["value"],r["unit"]) if r["qualifier"]=="recorded" else r["qualifier"]
            yield r,status


def aggregate(rows, include_points):
    districts, periods, points = {},defaultdict(list),{}
    for r,status in rows:
        d = r["district"]
        if d not in districts:
            districts[d] = (set(),set(),Counter(assessed=0,exceedance=0,review=0,unknown=0))
        sites, samples, counts = districts[d]
        sites.add(r["source_id"])
        samples.add(r["id"])
        if status in CATEGORIES:
            counts[CATEGORIES[status]] += 1
        if status in CATEGORIES or status=="within_acceptable":
            counts["assessed"] += 1
        elif status!="informational":
            counts["unknown"] += 1
        period = periods[r["parameter"],r["collected_at"][:7]]
        if status in CATEGORIES or status in ("within_acceptable","informational"):
            period.append(r["value"])
        if not include_points or not (8<=r["latitude"]<=14 and 76<=r["longitude"]<=81):
            continue
        code = r["source_id"]
        previous = points.get(code)
        if previous and previous["date"]>r["collected_at"]:
            continue
        if not previous or previous["date"]<r["collected_at"]:
            points[code] = dict(station=code,date=r["collected_at"],lat=r["latitude"],lon=r["longitude"],
                                district=d,status=status,values={})
        p = points[code]
        p["values"][r["parameter"]] = r["value"]
        if PRIORITY[status]>PRIORITY[p["status"]]:
            p["status"] = status
    trend = defaultdict(list)
    for (parameter,month), values in sorted(periods.items()):
        trend[parameter].append(dict(month=month,n=len(values),
                                     mean=round(sum(values)/len(values),4) if values else None))
    return dict(districts=[dict(district=d,stations=len(s),samples=len(a),**c)
                           for d,(s,a,c) in sorted(districts.items())],
                trend=trend,points=list(points.values()),standard=VERSION)


@router.get("/state/districts")
def district_names():
    ready()
    with closing(connect(STATE)) as db:
        return [r[0] for r in db.execute("SELECT DISTINCT district FROM samples ORDER BY district")]


@lru_cache(maxsize=8)
def encoded_insights(path, revision, options, points):
    # Bound the cache by storing encoded bytes, not several thousand Python objects.
    if all(v is None for _,v in options):
        body=precomputed(path,"map" if points else "analytics")
        if body is not None:
            return body
    return JSONResponse(aggregate(readings(dict(options)),points)).body


@router.get("/state/insights")
def insights(f=Depends(filters),points:bool=False):
    data = encoded_insights(STATE,STATE.stat().st_mtime_ns,tuple(f.items()),points)
    return Response(data,media_type="application/json")


def acknowledgements(key=None):
    if configured():
        if key:
            return store("ack",sample=key[0],parameter=key[1],version=RULE)
        return {(a["sample"],a["parameter"]):a["acknowledged_at"] for a in store("acks",version=RULE)}
    with closing(connect(STATE)) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS state_ack(sample INTEGER,parameter TEXT,version TEXT,
                      stamp TEXT DEFAULT CURRENT_TIMESTAMP,PRIMARY KEY(sample,parameter,version))""")
        if key:
            return db.execute("INSERT OR IGNORE INTO state_ack(sample,parameter,version) VALUES(?,?,?)",
                              (*key,RULE)).rowcount
        return {(a[0],a[1]):a[2] for a in db.execute(
            "SELECT sample,parameter,stamp FROM state_ack WHERE version=?",(RULE,))}


index_lock = Lock()


@lru_cache(maxsize=1)
def ordered_flags(path, revision):
    # Release references to rows from a previous snapshot.
    flag_groups.cache_clear()
    body=precomputed(path,"flags")
    if body is not None:
        return json.loads(body)
    return compute_flags()


def compute_flags():
    flags = [(r,CATEGORIES[status]) for r,status in readings({}) if status in CATEGORIES]
    flags.sort(key=lambda pair:(pair[1],-int(pair[0]["collected_at"].replace("-","")),
                                pair[0]["id"],pair[0]["parameter"]))
    return flags


@lru_cache(maxsize=8)
def flag_groups(path, revision, year, district, station, parameter):
    # Lists reference the existing rows. Never include live acknowledgements in this cache.
    groups = {"exceedance": [], "review": []}
    for row, kind in ordered_flags(path, revision):
        if year and row["collected_at"][:4] != year:
            continue
        if district is not None and row["district"].lower() != district:
            continue
        if station is not None and row["source_id"].lower() != station:
            continue
        if parameter and row["parameter"] != parameter:
            continue
        groups[kind].append(row)
    return groups


@router.get("/state/alerts")
def alerts(f=Depends(filters),category:Literal["exceedance","review"]|None=None,
           pending:bool=False,offset:int=Query(0,ge=0),limit:int=Query(40,ge=1,le=100)):
    ack = acknowledgements()
    with index_lock:
        groups = flag_groups(STATE, STATE.stat().st_mtime_ns,
                             str(f["year"]) if f["year"] else None,
                             f["district"].lower() if f["district"] is not None else None,
                             f["station"].lower() if f["station"] is not None else None,
                             f["parameter"])
    counts = {}
    # Pages show pending first, then acknowledged, preserving the original category order.
    active, done = [], []
    for kind, rows in groups.items():
        if ack:
            waiting, closed = [], []
            for row in rows:
                stamp = ack.get((row["id"], row["parameter"]))
                (closed if stamp else waiting).append(row)
        else:
            waiting, closed = rows, []
        counts[kind] = len(waiting) if pending else len(rows)
        if not category or category == kind:
            active.append((kind, waiting))
            if not pending:
                done.append((kind, closed))

    items = []
    for kind, rows in active + done:
        if offset >= len(rows):
            offset -= len(rows)
            continue
        for row in rows[offset:offset + limit - len(items)]:
            stamp = ack.get((row["id"], row["parameter"]))
            items.append(dict(row, category=kind, acknowledged_at=stamp))
        if len(items) == limit:
            break
        offset = 0
    return dict(total=counts[category] if category else sum(counts.values()),
                counts=counts, standard=VERSION, items=items)


@router.post("/admin/state-alerts/{sample}/{parameter}/ack")
def acknowledge(sample:int,parameter:str,token=Depends(require_admin)):
    ready()
    for r,status in readings({"parameter":parameter},sample):
        if status in CATEGORIES:
            return {"updated":acknowledgements((sample,r["parameter"]))}
    raise HTTPException(404,"No measured statewide alert")
