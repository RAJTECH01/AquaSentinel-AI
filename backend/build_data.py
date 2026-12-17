import csv, hashlib, json, sys, urllib.request
from datetime import datetime
from pathlib import Path
from collections import defaultdict
from fluoride import classify

URL = "https://nwdp.nwic.gov.in/dataset/ec277fd5-25d3-418e-90b2-5939691cbc22/resource/b8a99f60-4910-46a3-9907-fe5ab4305a38/download/ground_water_quality_manual_half_yearly_1972_2025.csv"
SHA = "5d02896d335efe04fa3b36400a929432f8cf60e0a55145705306205d4afd673a"
out = Path("data")
out.mkdir(exist_ok=True)
raw = Path(sys.argv[1]) if len(sys.argv)>1 else out/"TamilNadu.csv"
if not raw.exists():
    urllib.request.urlretrieve(URL, raw)
if hashlib.sha256(raw.read_bytes()).hexdigest()!=SHA:
    sys.exit("Snapshot differs. Review before importing.")
groups = defaultdict(dict)
excluded = []
with raw.open(encoding="utf-8-sig", newline="") as f:
    reader = csv.reader(f)
    next(reader)
    for n,r in enumerate(reader,2):
        if r[4] not in ("Dharmapuri","Krishnagiri"):
            continue
        try:
            date = datetime.strptime(r[9],"%d-%m-%Y").date()
            if not 2020<=date.year<=2023:
                continue
            code = r[0].strip()
            lat,lon,v = map(float,(r[7],r[8],r[24]))
            if code in ("","-") or not (8<=lat<=14 and 76<=lon<=81):
                raise ValueError
            flag = classify(v)
        except ValueError:
            excluded.append((n,"missing_or_invalid"))
            continue
        g = groups[code,date]
        if v in g:
            excluded.append((n,"duplicate"))
        else:
            g[v] = dict(row=n,station=code,name=r[1],district=r[4],lat=lat,lon=lon,date=date.isoformat(),fluoride_mg_l=v,flag=flag)
rows = []
for g in groups.values():
    if len(g)>1:
        excluded.extend((x["row"],"conflict") for x in g.values())
    else:
        rows.extend(g.values())
rows.sort(key=lambda x:(x["station"],x["date"]))
for district in ("Dharmapuri","Krishnagiri"):
    a=[x for x in rows if x["district"]==district]
    print(district,len(a),len(set(x["station"] for x in a)),sum(x["fluoride_mg_l"]>1.5 for x in a))
from collections import Counter
print(Counter(reason for _,reason in excluded))
with (out/"pilot.csv").open("w",newline="",encoding="utf8") as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)
with (out/"exclusions.csv").open("w",newline="") as f:
    csv.writer(f).writerows([("row","reason"),*sorted(excluded)])
(out/"pilot.json").write_text(json.dumps(dict(source=URL,sha256=SHA,ml_status="ML not validated",readings=rows)),encoding="utf8")

# Keep the legacy JSON and SQLite API on the same reviewed cohort.
from multi import expand
expand(raw, json.loads((out/"pilot.json").read_text(encoding="utf8")))
