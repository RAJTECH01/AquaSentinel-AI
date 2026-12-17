# Historical monitoring API

From backend/ in a Python 3.11 virtual environment run

    python -m pip install -r requirements.txt
    python build_data.py
    python -m unittest
    python -m uvicorn main:app

GET http://127.0.0.1:8000/api/readings returns source, sha256, ml_status and readings. Use Vite port 5173.
The importer fetches the NWDP Tamil Nadu half-yearly monitoring CSV, or accepts a local path. It verifies SHA256 before processing. Dates use DD-MM-YYYY. Row numbers include the header. See data/exclusions.csv for rejected row IDs. Historical fluoride categories follow dossier v3 p.11. No prediction or potability determination.

## Local database and historical queue

Startup imports data/pilot.json into data/monitoring.sqlite3. Use python storage.py to repeat the import manually. Keep one database per snapshot. Back up the database before changing snapshots to preserve acknowledgements. SQLite is local to each machine.

- GET /api/alerts?category=exceedance returns historical results above 1.5 mg/L.
- GET /api/alerts?category=review returns historical results above 1.0 through 1.5 mg/L.
- Add pending=true to filter unacknowledged entries. Without filters the list includes both categories. Join reading_id to readings.row. Timestamps are UTC. No notifications are sent.
- Local operator only: python storage.py --ack ROW_ID acknowledges one entry for the current rule. The HTTP API is read-only.
- GET /api/ml/feasibility screens the 2020–2023 pilot. Require two distinct dates and maximum pairwise Haversine span <=100 m. Positive means median above 1.5 mg/L. Cell indices are floor(median coordinate * 5) in latitude, longitude order. This exploratory grid cannot replace geographically independent validation.

Pilot result: 102 eligible stations (46 Dharmapuri, 56 Krishnagiri). Three single-date exclusions. Both positives are in Krishnagiri in the same 0.2 degree cell. No model is released. Before training, audit candidate districts for comparable sampling and establish separate positive regions for training and evaluation.
