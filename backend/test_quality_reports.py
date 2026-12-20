import csv
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from admin import require_admin
from cloud import store
from main import app
from quality import analyze
from quality_reports import select_visits
from review import summary

URL = "/api/reports/quality/export"
DIGEST = "c" * 64
FIXTURE = [
    dict(station=f"Monitor-{i}", date="2024-08-01", district="Chennai",
         latitude=12, longitude=78, EC=400, pH=7.1, TDS=150, chloride=12,
         fluoride=.5, NO3=80 if i == 9 else i)
    for i in range(10)
]


def read_rows(response):
    return list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig"))))


class QualityExportTests(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch("review.DATA", folder))
        self.enterContext(patch("cloud.LOCAL", folder / "test.sqlite3"))
        self.enterContext(patch("cloud.configured", return_value=False))
        public = analyze(FIXTURE, detail=True, source="recent")
        public["sha256"] = "b" * 64
        (folder / "quality-recent.json").write_text(json.dumps(public), encoding="utf-8")
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def admin(self):
        return patch.dict(app.dependency_overrides, {require_admin: lambda: "admin"})

    def test_recent_filters_and_metadata(self):
        params = dict(format="csv", dataset="recent", view="outliers", parameter="NO3",
                      search="  chenNAI ")
        self.assertEqual(self.client.post(URL, json=params).status_code, 401)
        with self.admin():
            response = self.client.post(URL, json=params)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertIn("aquasentinel-quality.csv", response.headers["content-disposition"])
        rows = read_rows(response)
        self.assertEqual([r["station"] for r in rows], ["Monitor-9"])
        self.assertEqual(rows[0]["NO3_mg_L"], "80")
        self.assertEqual(rows[0]["iqr_outliers"], "NO3")
        self.assertEqual(rows[0]["dataset_reference"], "b" * 64)
        self.assertEqual(rows[0]["unit_status"], "Assumed units in the state source")

    def insert_upload(self):
        store("import", id=DIGEST, filename="private.csv", rows=FIXTURE)
        store("review", id=DIGEST, status="approved", expected="pending",
              summary=summary(FIXTURE))

    def test_private_export_requires_admin_and_approval(self):
        self.insert_upload()
        params = dict(format="csv",dataset=DIGEST,view="outside",parameter="NO3")
        self.assertEqual(self.client.post(URL,json=params).status_code,401)
        with self.admin():
            response=self.client.post(URL,json=params)
            self.assertEqual(response.status_code,200)
            rows=read_rows(response)
            self.assertEqual([r["station"] for r in rows],["Monitor-9"])
            self.assertEqual(rows[0]["dataset_reference"],DIGEST)
            store("review",id=DIGEST,status="rejected",expected="approved",summary=None)
            self.assertEqual(self.client.post(URL,json=params).status_code,404)
        self.assertEqual(self.client.get("/api/dashboard/uploads/"+DIGEST).status_code,404)

    def test_pending_upload_has_no_export(self):
        store("import", id=DIGEST, filename="private.csv", rows=FIXTURE)
        with self.admin():
            response=self.client.post(URL,json=dict(format="pdf",dataset=DIGEST))
        self.assertEqual(response.status_code,404)

    def test_withdrawal_while_rendering_blocks_response(self):
        self.insert_upload()

        def render(*args):
            store("review",id=DIGEST,status="rejected",expected="approved",summary=None)
            return b"%PDF"

        with self.admin(), patch("quality_reports.pdf_bytes",side_effect=render):
            response=self.client.post(URL,json=dict(format="pdf",dataset=DIGEST))
        self.assertEqual(response.status_code,404)

    def test_pdf_and_empty_csv(self):
        with self.admin():
            pdf=self.client.post(URL,json=dict(format="pdf",dataset="recent",search="(invalid & name)"))
            empty=self.client.post(URL,json=dict(format="csv",dataset="recent",search="no result"))
            invalid=self.client.post(URL,json=dict(format="csv",dataset="historical",search="private-search"))
        self.assertEqual(pdf.status_code,200)
        self.assertTrue(pdf.content.startswith(b"%PDF"))
        self.assertEqual(pdf.headers["cache-control"],"no-store")
        self.assertEqual(empty.status_code,200)
        self.assertEqual(read_rows(empty),[])
        self.assertEqual(invalid.status_code,422)
        self.assertNotIn("private-search",invalid.text)

    def test_compare_uses_latest_matching_complete_sample(self):
        older=dict(FIXTURE[0], date="2024-02-01")
        newest=dict(FIXTURE[1], date="2025-01-01", NO3=None)
        data=analyze([older,*FIXTURE[:2],newest],detail=True)
        rows=select_visits(data["visits"],"compare","pH"," Chennai ")
        self.assertEqual([(r["station"],r["date"]) for r in rows],[("Monitor-0","2024-08-01")])
