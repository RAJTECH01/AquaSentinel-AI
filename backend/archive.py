"""Idempotent, one-time archive of the pinned statewide database and live pilot acks."""
import json
from urllib.request import urlopen
from audit import SHA
from cloud import store, configured
from assessment import VERSION
from multi import get_rows
from state_db import STATE

def archive():
    if not configured():
        raise RuntimeError("Configure Supabase first")
    rows = get_rows("""SELECT s.*,src.name FROM samples s JOIN sources src ON src.id=s.source_id
                       ORDER BY s.id""",path=STATE)
    index = {row["id"]:row for row in rows}
    for m in get_rows("SELECT * FROM measurements ORDER BY sample_id,parameter",path=STATE):
        index[m.pop("sample_id")].setdefault("measurements",[]).append(m)
    assert len(rows)==16929 and all(len(r["measurements"])==6 for r in rows)
    for start in range(0,len(rows),1000):
        store("archive",sha=SHA,rows=rows[start:start+1000])
    totals = store("counts",sha=SHA)
    assert totals==dict(samples=16929,stations=2409,slots=101574),totals
    print("Verified",totals,flush=True)


def migrate_acks():
    with urlopen("https://aquasentinel-rajtech01-api.onrender.com/api/alerts/measured",timeout=60) as resp:
        items = json.load(resp)
    pending = [r for r in items if r["acknowledged_at"]]
    for r in pending:
        store("ack",sample=r["sample_id"],parameter=r["parameter"],version=r["standard"],at=r["acknowledged_at"])
    saved = {(r["sample"],r["parameter"]) for r in store("acks",version=VERSION)}
    assert all((r["sample_id"],r["parameter"]) in saved for r in pending)
    print("Verified acknowledgements",len(pending))


if __name__=="__main__":
    archive()
    migrate_acks()
