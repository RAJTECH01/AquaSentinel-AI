import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from admin import require_admin
from main import app
from storage import connect


class StateIntelligence(unittest.TestCase):
    def setUp(self):
        path = Path(self.enterContext(tempfile.TemporaryDirectory()))/"sample.db"
        self.enterContext(patch("intelligence.STATE",path))
        self.enterContext(patch("reports.STATE",path))
        self.enterContext(patch("intelligence.configured",return_value=False))
        db = connect(path)
        db.executescript("""
        CREATE TABLE samples(id INTEGER,source_id TEXT,collected_at TEXT,district TEXT,latitude REAL,longitude REAL);
        INSERT INTO samples VALUES(1,'A','2022-07-01','East',11,78),
        (2,'A','2023-01-03','East',11,78),(3,'B','2023-01-02','West',0,0);
        CREATE TABLE measurements(sample_id INTEGER,parameter TEXT,value REAL,unit TEXT,qualifier TEXT);
        INSERT INTO measurements VALUES(1,'NO3',52,'mg/L','recorded'),
        (2,'NO3',40,'mg/L','recorded'),(2,'TDS',600,'mg/L','recorded'),
        (2,'EC',1500,'uS/cm','recorded'),(3,'NO3',NULL,'mg/L','conflict');
        """)
        db.close()
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def test_latest_and_districts(self):
        body = self.client.get("/api/state/insights?points=true").json()
        self.assertEqual(len(body["points"]),1)
        self.assertEqual(body["points"][0]["status"],"above_acceptable_conditional_range")
        self.assertEqual(body["districts"][0]["assessed"],3)
        self.assertEqual(body["districts"][1]["unknown"],1)
        self.assertEqual(body["trend"]["NO3"][1],dict(month="2023-01",mean=40,n=1))
        old = self.client.get("/api/state/insights?points=true&year=2022&district=east&parameter=NO3").json()
        self.assertEqual(old["points"][0]["status"],"outside_limit")
        self.assertEqual(old["districts"][0]["exceedance"],1)

    def test_queue(self):
        url="/api/state/alerts"
        data=self.client.get(url+"?limit=1").json()
        self.assertEqual(data["counts"],dict(exceedance=1,review=1))
        self.assertEqual(len(data["items"]),1)
        self.assertEqual(self.client.get(url+"?offset=1").json()["items"][0]["parameter"],"TDS")
        self.assertEqual(self.client.get(url+"?year=2023&category=exceedance").json()["total"],0)
        self.assertEqual(self.client.get(url+"?year=2026").status_code,422)

    def test_acknowledge(self):
        url="/api/admin/state-alerts/"
        self.assertEqual(self.client.post(url+"1/NO3/ack").status_code,401)
        with patch.dict(app.dependency_overrides,{require_admin:lambda:"admin"}):
            self.assertEqual(self.client.post(url+"2/EC/ack").status_code,404)
            self.assertEqual(self.client.post(url+"2/NO3/ack").status_code,404)
            for updated in (1,0):
                self.assertEqual(self.client.post(url+"1/NO3/ack").json()["updated"],updated)
        self.assertEqual(self.client.get("/api/state/alerts?pending=true").json()["total"],1)

    def test_pagination_tracks_new_acknowledgements(self):
        url = "/api/state/alerts"
        self.assertEqual(self.client.get(url).json()["items"][0]["parameter"], "NO3")
        with patch("intelligence.acknowledgements", return_value={(1, "NO3"): "today"}):
            page = self.client.get(url + "?offset=1&limit=1").json()
            self.assertEqual(page["items"][0]["acknowledged_at"], "today")
            self.assertEqual(page["total"], 2)
            self.assertEqual(self.client.get(url + "?category=review").json()["total"], 1)
            self.assertEqual(self.client.get(url + "?pending=true").json()["counts"],
                             {"review": 1, "exceedance": 0})
            self.assertEqual(self.client.get(url + "?offset=2").json()["items"], [])
