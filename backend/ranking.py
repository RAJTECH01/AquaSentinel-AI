"""Historical pilot comparisons, not drinking-water recommendations."""
from assessment import LIMITS, VERSION, evaluate
from feasibility import distance
from multi import get_rows, DB


def compare(lat, lon, year, radius_km, limit, path=DB):
    # A conservative latitude band prunes remote sites before joining measurements.
    band=radius_km/110
    rows = get_rows("""WITH latest AS (
        SELECT s.*, ROW_NUMBER() OVER(PARTITION BY source_id ORDER BY collected_at DESC,id DESC) AS pos
        FROM samples s WHERE collected_at BETWEEN ? AND ?)
        SELECT l.id,l.source_id,l.collected_at,l.latitude,l.longitude,s.name,s.district,
               m.parameter,m.value,m.unit,m.unit_status
        FROM latest l JOIN sources s ON s.id=l.source_id
        LEFT JOIN measurements m ON m.sample_id=l.id WHERE pos=1 AND l.latitude BETWEEN ? AND ?""",
        (f"{year}-01-01",f"{year}-12-31",lat-band,lat+band),path)
    grouped = {}
    for r in rows:
        grouped.setdefault(r["id"],[]).append(r)
    return rank(list(grouped.values()),lat,lon,radius_km,limit,year)


def rank(groups, lat, lon, radius, limit, year):
    ranked, incomplete = [], []
    for rows in groups:
        r = rows[0]
        y,x = r["latitude"],r["longitude"]
        if y is None or x is None or not (-90<=y<=90 and -180<=x<=180):
            continue
        km = distance(dict(lat=lat,lon=lon),dict(lat=y,lon=x))/1000
        if km > radius:
            continue
        results = evaluate([v for v in rows if v["parameter"]])["results"]
        def keys(*states):
            return [k for k in LIMITS if results[k]["status"] in states]
        item = {k:r[k] for k in ("id","source_id","name","district","collected_at","latitude","longitude")}
        item.update(distance_km=round(km,3),outside=keys("outside_limit"),
                    review=keys("above_acceptable_conditional_range"),missing=keys("missing","invalid"),
                    measurements={k:{f:v.get(f) for f in ("value","unit","unit_status","status")}
                                  for k,v in results.items()})
        (incomplete if item["missing"] else ranked).append(item)
    ranked.sort(key=lambda a:(len(a["outside"]),len(a["review"]),
                              -int(a["collected_at"].replace("-","")),a["distance_km"],a["source_id"]))
    incomplete.sort(key=lambda a:(a["distance_km"],a["source_id"]))
    return dict(year=year,standard=VERSION,comparable_count=len(ranked),incomplete_count=len(incomplete),
                ranked=ranked[:limit],unranked=incomplete[:limit],
                order="Fewest outside limits, fewest conditional reviews, newest date, nearest, station code",
                safety="unverified",warning="Historical monitoring stations only. Units assumed. No arsenic or microbiology. No drinking-water recommendation.")


