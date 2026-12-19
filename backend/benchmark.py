"""Local ASGI timings only. Build the pilot and statewide data first."""
import os
from statistics import median
from time import perf_counter

from fastapi.testclient import TestClient

from main import app


def benchmark():
    if os.getenv("AQUA_SUPABASE_URL") or os.getenv("RENDER"):
        raise RuntimeError("Run offline with local SQLite only")
    with TestClient(app) as client:
        for path in ("dashboard","state/insights?points=true","state/alerts",
                     "state/sources/compare?lat=13&lon=80"):
            elapsed = []
            for _ in range(4):
                start = perf_counter()
                response = client.get("/api/"+path,headers={"accept-encoding":"gzip"})
                response.raise_for_status()
                elapsed.append(round((perf_counter()-start)*1000,1))
            print(path, "first_ms",elapsed[0],"warm_ms",median(elapsed[1:]),
                  "encoded_bytes",response.headers.get("content-length","streamed"),
                  response.headers.get("content-encoding","identity"))


if __name__=="__main__":
    benchmark()
