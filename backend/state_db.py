"""Rebuild a separate statewide index from the pinned raw monitoring file."""
import csv
import hashlib
import sys
from collections import defaultdict
from contextlib import closing
from pathlib import Path

from audit import SHA, parse_date
from multi import DATA, FIELDS, UNITS
from storage import connect

STATE = DATA/"state.sqlite3"


def build(raw, path=STATE):
    if hashlib.sha256(raw.read_bytes()).hexdigest() != SHA:
        raise ValueError("Wrong snapshot")
    groups = defaultdict(list)
    with raw.open(encoding="utf-8-sig",newline="") as f:
        reader = csv.reader(f)
        next(reader)
        for n,r in enumerate(reader,2):
            day = parse_date(r[9])
            if not 2020 <= day.year <= 2023 or r[0].strip() in ("","-"):
                continue
            try:
                if not (8<=float(r[7])<=14 and 76<=float(r[8])<=81):
                    continue
            except ValueError:
                continue
            groups[r[0].strip(),day.isoformat()].append((n,r))
    sources, samples, values = {}, [], []
    for (code,date), rows in sorted(groups.items()):
        n,r = rows[0]
        sources[code] = (code,r[1],r[4])
        samples.append((n,code,date,float(r[7]),float(r[8]),r[4],",".join(str(i) for i,_ in rows)))
        for k,col in FIELDS.items():
            observed = {float(v[col]) for _,v in rows if v[col].strip()}
            val = next(iter(observed)) if len(observed)==1 else None
            reason = "conflict" if len(observed)>1 else "missing" if not observed else "recorded"
            values.append((n,k,val,UNITS[k],"unitless" if k=="pH" else "assumed",reason))
    if (len(samples),len(sources)) != (16929,2409):
        raise ValueError("Unexpected cohort")
    DATA.mkdir(exist_ok=True)
    with closing(connect(path)) as db, db:
        db.executescript("""
        BEGIN IMMEDIATE;
        DROP TABLE IF EXISTS public_cache;
        DROP TABLE IF EXISTS measurements;
        DROP TABLE IF EXISTS samples;
        DROP TABLE IF EXISTS sources;
        CREATE TABLE sources(id TEXT PRIMARY KEY,name TEXT,district TEXT);
        CREATE TABLE samples(id INTEGER PRIMARY KEY,source_id TEXT REFERENCES sources(id),
         collected_at TEXT,latitude REAL,longitude REAL,district TEXT,raw_rows TEXT,
         UNIQUE(source_id,collected_at));
        CREATE TABLE measurements(sample_id INTEGER REFERENCES samples(id),parameter TEXT,
         value REAL,unit TEXT,unit_status TEXT,qualifier TEXT,PRIMARY KEY(sample_id,parameter));
        """)
        db.execute("CREATE INDEX samples_district ON samples(district COLLATE NOCASE)")
        db.execute("CREATE INDEX samples_station ON samples(source_id COLLATE NOCASE)")
        db.executemany("INSERT INTO sources VALUES(?,?,?)",sources.values())
        db.executemany("INSERT INTO samples VALUES(?,?,?,?,?,?,?)",samples)
        db.executemany("INSERT INTO measurements VALUES(?,?,?,?,?,?)",values)
        print([tuple(r) for r in db.execute("SELECT qualifier,count(*) FROM measurements GROUP BY qualifier")])
        print(len(sources),len(samples),len(values))


if __name__=="__main__":
    build(Path(sys.argv[1]) if len(sys.argv)>1 else DATA/"TamilNadu.csv")

