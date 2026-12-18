import csv
import hashlib
import io
import json
import re
from datetime import date
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from starlette.concurrency import run_in_threadpool
from admin import require_admin
from assessment import classify
from cloud import store
from multi import UNITS

router = APIRouter(prefix="/api/admin/datasets", dependencies=[Depends(require_admin)])
COLUMNS = ["station","date","latitude","longitude",*UNITS]
LIMIT = 2*1024*1024


def parse(raw):
    errors, rows, seen = [], [], set()
    try:
        reader = csv.reader(io.StringIO(raw.decode("utf-8-sig"),newline=""), strict=True)
        if next(reader,None)!=COLUMNS:
            raise HTTPException(422,[dict(row=1,error="Expected "+",".join(COLUMNS))])
        for fields in reader:
            line = reader.line_num
            if not fields:
                continue
            if len(rows)+len(errors)>=5000:
                raise HTTPException(413,"Maximum 5000 rows")
            try:
                if len(fields)!=len(COLUMNS):
                    raise ValueError("Column count")
                row = dict(zip(COLUMNS,(v.strip() for v in fields)))
                if not re.fullmatch(r"[\w][\w ./()-]{0,79}",row["station"]):
                    raise ValueError("Station ID")
                try:
                    day = date.fromisoformat(row["date"])
                    if day.isoformat()!=row["date"] or day>date.today():
                        raise ValueError
                except ValueError:
                    raise ValueError("Date must be YYYY-MM-DD and not future")
                for k,low,high in [("latitude",8,14),("longitude",76,81)]:
                    try:
                        row[k] = float(row[k])
                        if not low<=row[k]<=high:
                            raise ValueError
                    except ValueError:
                        raise ValueError(k+" outside TN bounds or invalid")
                for k,unit in UNITS.items():
                    try:
                        row[k] = float(row[k]) if row[k] else None
                        if classify(k,row[k],unit)=="invalid":
                            raise ValueError
                    except ValueError:
                        raise ValueError("Invalid "+k)
                if all(row[k] is None for k in UNITS):
                    raise ValueError("No measurements")
                key = row["station"],row["date"]
                if key in seen:
                    raise ValueError("Duplicate station and date")
                seen.add(key)
                rows.append(row)
            except ValueError as exc:
                errors.append(dict(row=line,error=str(exc)))
    except (UnicodeError,csv.Error):
        raise HTTPException(422,[dict(row=locals().get("reader") and reader.line_num,error="Invalid UTF-8 or CSV")])
    if errors or not rows:
        raise HTTPException(422,errors[:100] or [dict(row=2,error="Empty dataset")])
    return sorted(rows,key=lambda r:(r["station"],r["date"]))


def process(raw, filename, preview):
    rows = parse(raw)
    digest = hashlib.sha256(json.dumps(rows,sort_keys=True).encode()).hexdigest()
    result = dict(id=digest,row_count=len(rows),preview=preview)
    if not preview:
        result.update(store("import",id=digest,filename=filename,rows=rows))
    return result


@router.post("")
async def upload(request:Request,filename:str=Query(max_length=120,pattern=r"^[\w][\w .()-]*\.[cC][sS][vV]$"),
                 preview:bool=True):
    if request.headers.get("content-type","").split(";")[0]!="text/csv":
        raise HTTPException(415,"Expected text/csv")
    data = bytearray()
    async for block in request.stream():
        if len(data)+len(block)>LIMIT:
            raise HTTPException(413,"Maximum 2 MiB")
        data.extend(block)
    return await run_in_threadpool(process,data,filename,preview)


@router.get("")
def history():
    return store("history")


@router.get("/{dataset_id}")
def observations(dataset_id:str):
    if not re.fullmatch("[a-f0-9]{64}",dataset_id):
        raise HTTPException(404,"Invalid ID")
    rows = store("read",id=dataset_id)
    if not rows:
        raise HTTPException(404,"Unknown dataset")
    return rows
