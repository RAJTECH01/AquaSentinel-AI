import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from main import app
from admin import require_admin
from cloud import with_acknowledgements
from datasets import COLUMNS

CSV = ",".join(COLUMNS)+"\nA,2023-01-01,12,78,500,7,280,25,60,\n"
PATH = "/api/admin/datasets"


class PhaseSix(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.enterContext(patch("cloud.LOCAL",Path(folder.name)/"imports.db"))
        self.enterContext(patch("cloud.configured",return_value=False))

    def authorize(self):
        self.enterContext(patch.dict(app.dependency_overrides,{require_admin:lambda: "test"}))

    def send(self, data, preview=False):
        return self.client.post(PATH,params=dict(filename="sample.csv",preview=preview),
                                content=data,headers={"content-type":"text/csv"})

    def test_protected(self):
        self.assertEqual(self.send(CSV).status_code,401)
        self.assertEqual(self.client.get(PATH).status_code,401)

    def test_preview_and_idempotency(self):
        self.authorize()
        self.assertTrue(self.send(CSV,True).json()["preview"])
        self.assertEqual(self.client.get(PATH).json(),[])
        result = self.send(CSV).json()
        self.assertFalse(result["duplicate"])
        self.assertTrue(self.send(CSV.replace("500","500.0")).json()["duplicate"])
        self.assertEqual(len(self.client.get(PATH).json()),1)
        stored = self.client.get(PATH+"/"+result["id"]).json()
        self.assertIsNone(stored[0]["fluoride"])
        self.assertEqual(stored[0]["pH"],7)

    def test_rollback_and_limits(self):
        self.authorize()
        for bad in ("A,2023-01-01,12,78,500,7,280,25,60,", "B,2024-02-30,12,78,1,,,,,",
                    "C,2023-02-02,12,78,,,,,,", "D,2023-02-02,12,78,inf,,,,,",
                    "E,2023-02-02,12,78,,15,,,,","F,2023-02-02,0,78,5,,,,,"):
            r = self.send(CSV+bad)
            self.assertEqual(r.status_code,422)
            self.assertEqual(r.json()["detail"][0]["row"],3)
        self.assertEqual(self.send("x"*2097153).status_code,413)
        self.assertEqual(self.client.get(PATH).json(),[])

    def test_cloud_ack(self):
        with patch("cloud.configured",return_value=True), patch("cloud.store",return_value=[
                dict(sample=1,parameter="pH",acknowledged_at="2026-01-01")]):
            self.assertEqual(with_acknowledgements([dict(sample_id=1,parameter="pH")],True),[])

    @patch("prediction.visits")
    def test_station(self, visits):
        visits.return_value = []
        post = lambda: self.client.post("/api/predictions",json={"station":"A"})
        self.assertEqual(post().status_code,404)
        visits.return_value = [{"NO3":None}]
        self.assertEqual(post().status_code,422)
        visits.return_value = [dict(station="A",date="2023-01-12",latitude=12,longitude=78,
            EC=None,pH=7,NO3=32,chloride=None,fluoride=None,TDS=100)]
        data = post().json()
        self.assertTrue(data["research_only"])
        self.assertTrue(0 <= data["score"] <= 1)
        self.assertEqual(data["score"]>=data["cutoff"],data["predicted_exceedance"])
