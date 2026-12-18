# Phase 6

Mutable uploads and alert acknowledgements use a private Supabase PostgreSQL schema.
The immutable statewide snapshot is archived there. Public queries and inference read
the reproducible indexed SQLite copy built from the pinned government file.
Admin sessions still expire in memory. Database retention depends on the provider
and project lifecycle. Keep separate backups.

## Setup

Use Python 3.12, install requirements.txt and httpx for tests, then run the data
build in README.md. With no cloud variables and outside Render, uploads use
data/imports.sqlite3 and acknowledgements stay in the local pilot database.
Run python -m unittest and uvicorn main:app. No ML installation is needed to serve.

For a new Supabase project, run cloud.sql as the database owner. Register only the
hex SHA-256 digest of a random 32-byte token encoded as hex in aqua.access_key(hash)
(hash the literal token string). Set AQUA_SUPABASE_URL, AQUA_SUPABASE_KEY
(publishable) and AQUA_STORE_TOKEN (original token string) on the backend only.
The RPC checks the token header before any operation. Never expose this token
to the frontend. Rotate by adding the new digest, deploying and removing the old digest.
Run python -c "from archive import archive; archive()" to backfill and count the
statewide records. The separate migrate_acks helper is specific to the existing
AquaSentinel pilot URL. No automatic database write on build.

## Admin import

POST /api/admin/datasets?filename=example.csv&preview=true with a bearer session,
Content-Type text/csv and raw UTF-8 body. Repeat with preview=false to commit.
Required header in order:

    station,date,latitude,longitude,EC,pH,TDS,NO3,chloride,fluoride

Use YYYY-MM-DD, TN bounding box, EC in uS/cm, pH unitless, remaining values in
mg/L. Supply at least one measurement per row. Blank values remain null.
Limits are 2 MiB and 5,000 records. First 100 row errors returned, no partial import.
Duplicate station/date within a file fails. Normalized content hashes ignore
row order and filename. Changed imports are separate snapshots. GET the same
path for the latest 100 imports, append /{id} for normalized JSON. Uploads are
private and do not automatically modify public results or retrain the model.

## Research API

POST /api/predictions with JSON {"station":"TNGWOB10001"}. Uses the last historical
measurement and earlier visits. No fixed forecast horizon. Unknown station returns
404, missing or conflicting last nitrate returns 422. The score is uncalibrated.
No prediction creates an alert or a drinking water recommendation.

Install requirements-ml.txt too and run python train_v3.py after state_db.py.
Selection uses 2022 F1 with recall >= 0.78, then refits on targets through 2022.
Features include current chemistry, coordinates and nitrate history through the
origin visit only. Exported JSON trees must match sklearn on all 4,156 evaluation
pairs. See evaluation-v3.json. The 2023 benchmark has been used before and stations
may recur. Improvement is small, with ten more false positives than v2. Independent
later-year validation, unit confirmation and calibration remain outstanding.
