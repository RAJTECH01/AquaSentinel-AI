import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from admin import require_admin
from datasets import COLUMNS
from main import app
from quality import analyze, flag_bounds
from review import summary


def sample(i):
    return dict(station=f"Private-{i}", date="2024-01-01", latitude=12, longitude=78,
                EC=600, pH=7, TDS=220, NO3=100 if i == 9 else i, chloride=20, fluoride=.4)


class QualityTests(unittest.TestCase):
    def test_outliers_do_not_replace_measured_results(self):
        rows = [sample(i) for i in range(10)]
        rows[2]["pH"] = 9
        rows[0]["TDS"] = None
        rows[1]["conflicts"] = ["NO3"]
        result = analyze(rows, detail=True)
        self.assertEqual(result["conflict"], 1)
        self.assertEqual(result["missing"], 1)
        self.assertEqual(result["recorded"], 58)
        self.assertEqual(result["outliers"], 1)
        self.assertEqual(result["outside"], 2)
        self.assertEqual(result["visits"][-1]["outliers"], ["NO3"])
        self.assertEqual(result["visits"][2]["outside"], ["pH"])
        self.assertEqual(result["visits"][2]["outliers"], [])
        self.assertEqual(rows[9]["NO3"], 100)
        self.assertIsNone(flag_bounds([1]*8))
        self.assertIsNone(flag_bounds(list(range(7))))
        self.assertEqual(flag_bounds(list(range(9))), (-4, 12))

    def test_no_private_data_in_summary(self):
        data = summary([sample(i) for i in range(10)])
        self.assertEqual(data["quality"]["outliers"], 1)
        for key in ("visits", "Private-", "latitude", "fences", "longitude"):
            self.assertNotIn(key, json.dumps(data))

    def test_public_approval_and_revocation(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch("cloud.LOCAL", root/"test.db"))
        self.enterContext(patch("cloud.configured", return_value=False))
        client = TestClient(app)
        self.addCleanup(client.close)
        csv = ",".join(COLUMNS)+"\n"+"\n".join(
            ",".join(str(sample(i)[k]) for k in COLUMNS) for i in range(10))
        with patch.dict(app.dependency_overrides,{require_admin:lambda:"fixture"}):
            response = client.post("/api/admin/datasets?preview=false&filename=q.csv",
                                   headers={"content-type":"text/csv"},content=csv)
            key = response.json()["id"]
            url = "/api/admin/datasets/"+key
            public = "/api/dashboard/uploads/"+key
            self.assertEqual(client.get(url+"/quality").status_code, 404)
            self.assertEqual(client.get(public).status_code, 404)
            self.assertEqual(client.post(url+"/review",json=dict(status="approved",expected="pending")).status_code,200)
            detail = client.get(url+"/quality")
            self.assertEqual(detail.headers["cache-control"],"no-store")
            self.assertEqual(len(detail.json()["visits"]),10)
        self.assertEqual(client.get(url+"/quality").status_code,401)
        published = client.get(public)
        self.assertEqual(published.json()["quality"]["outliers"],1)
        self.assertNotIn("Private-",published.text)
        with patch.dict(app.dependency_overrides,{require_admin:lambda:"fixture"}):
            self.assertEqual(client.post(url+"/review",json=dict(status="rejected",expected="approved")).status_code,200)
            self.assertEqual(client.get(url+"/quality").status_code,404)
        self.assertEqual(client.get(public).status_code,404)

    def test_quality_views(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        client = TestClient(app)
        self.addCleanup(client.close)
        with patch("review.DATA",root):
            self.assertEqual(client.get("/api/quality?period=unknown").status_code,422)
            self.assertEqual(client.get("/api/quality").status_code,503)
            (root/"quality-recent.json").write_text(json.dumps(analyze([sample(0)],source="recent")))
            self.assertEqual(client.get("/api/quality").json()["source"],"recent")
