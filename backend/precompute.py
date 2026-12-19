"""Prepare immutable, unfiltered public views at Render build time."""
from contextlib import closing

from fastapi.responses import JSONResponse

from assessment import VERSION
from intelligence import aggregate, compute_flags, readings
from reports import records, summary
from state_db import SHA, STATE
from storage import connect


def prepare():
    filters = dict(year=None, district=None, parameter=None, station=None)
    dashboard = summary(records(filters),filters)
    insights = aggregate(readings(filters),True)
    flags = [(dict(row),category) for row,category in compute_flags()]
    if len(insights["points"]) != dashboard["stations"]:
        raise ValueError("Map count mismatch")
    expected = sum(dashboard["status"][k] for k in ("outside_limit","above_acceptable_conditional_range"))
    if len(flags) != expected:
        raise ValueError("Alert count mismatch")
    views = dict(dashboard=dashboard, map=insights, analytics=dict(insights,points=[]), flags=flags)
    with closing(connect(STATE)) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS public_cache(
                      key TEXT PRIMARY KEY,standard TEXT,snapshot TEXT,body BLOB)""")
        for key, view in views.items():
            db.execute("INSERT OR REPLACE INTO public_cache VALUES(?,?,?,?)",
                       (key,VERSION,SHA,JSONResponse(view).body))
    print("Prepared public summaries for",dashboard["stations"],"stations")


if __name__ == "__main__":
    prepare()
