# AquaSentinel checks and release process

GitHub Actions runs the quality workflow for pushes to main and ci/**, pull
requests targeting main, and manual dispatch. The workflow has read-only access
to repository contents. It does not require production secrets. Backend tests
use isolated fixtures. Python package checks include the offline ML dependency
set. The frontend job uses the lockfile, audits high and critical advisories,
checks types, builds the app and exercises Chrome at two widths against a
synthetic local API. The generated browser test bundle is never published.

Both existing Render services track main, with After CI Checks Pass selected.
Render builds the affected service from the checked commit in its configured
root directory. This is a deployment gate. It does not block merging a change.
Check the GitHub run and Render Events for the same commit, then check /healthz,
the dashboard and representative pages. If a release needs reverting, revert the
source commit through Git and run the checks again. Do not reset shared history.
Blueprint sync is unnecessary for this change.

## Local reproduction

Install backend/requirements.txt and httpx==0.28.1 with Python 3.12. Run
python -m unittest discover in backend. Run npm ci, npm test and npm run build
in frontend using Node 24. For the browser test, build with VITE_API_BASE_URL set
to http://127.0.0.1:5196 and run python backend/ci_browser.py from the repository
root with Chrome installed. Omit that environment override for production.
The frontend policy allows the production API, same-origin requests, and local
development APIs on port 8000. Review connect-src if moving the API.

After building the historical databases, run python benchmark.py in backend
without cloud variables. Compare the first request with the median of three
subsequent identical requests. These are local ASGI measurements including
serialization. They exclude public network delays, Render startup and Supabase
latency. The caches hold only immutable historical data keyed by database path,
file modification time and filters where applicable. Acknowledgements are
reloaded for every alert request. Render builds the unfiltered map, dashboard, analytics and measured flags into the statewide SQLite file. Rebuilding the index drops those views and the API falls back to the underlying data.
The map cache is bounded to eight encoded
responses. CSV and PDF data is read row by row. Output files are still buffered.

## Security coverage and limits

The tests check role requirements, session invalidation, error redaction,
CORS, cache headers, body size, temporary login throttling, approval visibility
and the notification recipient. The login counter is process-local and based
on the server-provided client address. Users sharing a proxy address may share
a cooldown. A multi-instance deployment should move it to shared storage.
Keep admin keys random and out of source control. The current access model
uses one shared administrator key. Local tests and public page checks do not
constitute a penetration test, capacity certification or independent audit.
