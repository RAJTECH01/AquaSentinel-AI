# AquaSentinel AI

A bilingual groundwater monitoring prototype for Tamil Nadu. It shows dated government measurements, standards-based screening and a research model for next-visit nitrate exceedance. It also provides municipal sample evidence, lab lookup, admin review and filtered exports. Drinking-water safety requires current source-specific evidence and appropriate testing.

[Live dashboard](https://aquasentinel-rajtech01.onrender.com/#/dashboard) · [Public source evidence](https://aquasentinel-rajtech01.onrender.com/#/sources/evidence) · [Live API health](https://aquasentinel-rajtech01-api.onrender.com/healthz)

## Run locally

Use Python 3.12, Node.js 24, Git and an internet connection for the first install. The setup below uses PowerShell. On macOS or Linux, use `python3.12`, `.venv/bin/python`, `npm` and `export VITE_API_BASE_URL=http://127.0.0.1:8000`.

Clone the repo and prepare the backend from its directory.

```powershell
git clone https://github.com/RAJTECH01/AquaSentinel-AI.git
Set-Location AquaSentinel-AI/backend
py -3.12 -m venv .venv
./.venv/Scripts/python.exe -m pip install -r requirements.txt httpx==0.28.1
./.venv/Scripts/python.exe build_data.py
./.venv/Scripts/python.exe state_db.py
./.venv/Scripts/python.exe precompute.py
./.venv/Scripts/python.exe build_quality.py
./.venv/Scripts/python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

`build_data.py` downloads the published Tamil Nadu file to `backend/data/TamilNadu.csv` and checks its pinned checksum. If the host is slow, download that exact file using the link in [Phase 8](backend/PHASE8.md) and place it at that path before retrying. Rebuilds reject an unexpected source revision. Confirm `http://127.0.0.1:8000/healthz` returns `status: ok` before opening the frontend.

From a second terminal at the repository root, run:

```powershell
Set-Location frontend
npm.cmd ci --ignore-scripts
$env:VITE_API_BASE_URL = "http://127.0.0.1:8000"
npm.cmd run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

Open `http://127.0.0.1:5173`. Set the local API variable before starting Vite. Without the override, the frontend uses the live Render API.

For a local admin demo, run `./.venv/Scripts/python.exe admin.py` once from `backend/`. Open `backend/data/admin.key` locally and use the key on the local Admin page. The local demo uses SQLite. The server needs no Supabase or Resend credentials to show data, import and review a CSV, acknowledge alerts or export reports. Keep the generated key and any private data out of Git and screenshots.

## Demo in five steps

1. **Dashboard → Water map.** Filter the 2020–23 monitoring data by district or parameter. Open a clustered point to see its dated reading.
2. **Dashboard → Data quality.** Select the 2024–25 government cohort, choose **Statistical outliers** and **Nitrate**. The pinned snapshot has 98 matching visits. After signing in, use **Download filtered PDF** or **Download filtered CSV**. The CSV contains all matches, including rows beyond the visible page. Reports for the 2020–23 baseline remain under **Reports**.
3. **AI research.** Select V5 and run a research prediction for station `TNGWOB10001`. Inspect the last measurement, next-sample probability, feature explanation, CGWB comparison and drift table. Government quality and approved uploads have separate data views. V5 uses the frozen historical inference inputs.
4. **Stations → Public source evidence and labs.** Select Vellore and open the **Old Town Tap** source. Match report page 6 and sample **61822**. Select Krishnagiri to see the official lab fallback when the registry has no matched report.
5. **Admin → Dataset.** Download the CSV template, preview the import, commit it and review the result. Approval publishes aggregate counts. Row-level quality and downloads require an admin session. Withdraw the demo upload when finished.

## Test and contribute

Run `./.venv/Scripts/python.exe -m unittest discover` from `backend/`. Run `npm.cmd test` and `npm.cmd run build` from `frontend/`. Use [QUALITY.md](QUALITY.md) for the isolated Chrome fixture and release checks. The production pipeline runs those checks through GitHub Actions before Render auto-deploys.

Work from an up-to-date `main` branch. Use a feature branch and a pull request with verification steps when collaborating. Keep credentials, private observations, generated database files and raw downloads out of source control.

- [Backend setup and API](backend/README.md)
- [Data sources, coverage and quality exports](backend/PHASE8.md)
- [Nitrate calibration and drift methods](backend/PHASE9.md)
- [External validation and automatic drift checks](backend/PHASE10.md)
- [Official source evidence and data recovery](backend/PHASE11.md)
