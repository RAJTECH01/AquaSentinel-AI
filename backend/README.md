# Historical monitoring API

From backend/ in a Python 3.11 virtual environment run

    python -m pip install -r requirements.txt
    python build_data.py
    python -m unittest
    python -m uvicorn main:app

GET http://127.0.0.1:8000/api/readings returns source, sha256, ml_status and readings. Use Vite port 5173.
The importer fetches the NWDP Tamil Nadu half-yearly monitoring CSV, or accepts a local path. It verifies SHA256 before processing. Dates use DD-MM-YYYY. Row numbers include the header. See data/exclusions.csv for rejected row IDs. Historical fluoride categories follow dossier v3 p.11. No prediction or potability determination.
