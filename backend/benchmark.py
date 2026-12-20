"""Offline ASGI benchmark with a local statewide SQLite database and httpx."""
import asyncio
import os
from statistics import median
from time import perf_counter

import httpx

from main import app

ROUTES = ("dashboard", "state/sources", "state/alerts",
          "state/insights?points=true", "state/sources/compare?lat=13&lon=80")


async def benchmark():
    if os.getenv("AQUA_SUPABASE_URL") or os.getenv("RENDER"):
        raise RuntimeError("Run offline with local SQLite only")
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://localhost/api/") as client:
        for path in ROUTES:
            async def hit():
                start = perf_counter()
                response = await client.get(path, headers={"accept-encoding": "gzip"})
                response.raise_for_status()
                return (perf_counter() - start) * 1000, response

            first, response = await hit()
            warm = [(await hit())[0] for _ in range(7)]
            parallel = []
            for _ in range(5):
                burst = await asyncio.gather(*(hit() for _ in range(4)))
                parallel.extend(ms for ms, _ in burst)
            print(path, "first_ms", round(first, 1), "warm_ms", round(median(warm), 1),
                  "parallel4_median_ms", round(median(parallel), 1),
                  "parallel4_p95_ms", round(sorted(parallel)[18], 1),
                  "encoded_bytes", response.headers.get("content-length", "streamed"),
                  response.headers.get("content-encoding", "identity"))


if __name__ == "__main__":
    asyncio.run(benchmark())
