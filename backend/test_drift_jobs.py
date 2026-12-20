import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from admin import require_admin
from cloud import store
from drift_jobs import VERSION, heartbeat, sweep
from main import app
from notifications import drain

ADMIN = "/api/admin/datasets"
PUBLIC = "/api/dashboard/uploads"


class DriftJobTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch("cloud.LOCAL", Path(folder) / "test.sqlite"))
        self.enterContext(patch("cloud.configured", return_value=False))
        self.enterContext(patch.dict(os.environ, {"RESEND_API_KEY": "mock", "AQUA_NOTIFY_TO": "test@example.org"}))
        self.enterContext(patch("drift_jobs._last_check", None))
        self.enterContext(patch("drift_jobs._failed", False))
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    @staticmethod
    def fixture(count=101):
        # One deliberately shifted parameter. Historical rows for the same stations
        # must not inflate the current window count.
        recent = [
            dict(station=f"Private-{i}", date="2026-05-01", latitude=12, longitude=78,
                 EC=400, pH=13, TDS=200, NO3=25, chloride=15, fluoride=.5)
            for i in range(count)
        ]
        return recent + [dict(row, date="2024-05-01", pH=7.1) for row in recent]

    def add(self, dataset="x", count=101, approved=True):
        store("import", id=dataset, filename="private.csv", rows=self.fixture(count))
        if approved:
            store("review", id=dataset, status="approved", expected="pending", summary={"samples": count * 2})
        return dataset

    @patch("notifications.deliver")
    def test_auto_scan_and_only_one_drift_email(self, sender):
        dataset = self.add()
        self.add("pending", approved=False)
        self.assertEqual(heartbeat()["status"], "waiting")
        self.assertEqual(sweep(), 1)
        self.assertEqual(sweep(), 0)
        self.assertEqual(heartbeat()["status"], "ok")
        saved = store("drift_run", id=dataset, version=VERSION)
        stats = saved["report"]
        self.assertEqual((stats["window_year"], stats["n"]), (2026, 101))
        self.assertIn("pH", stats["high"])
        self.assertEqual(saved["email"], "queued")
        self.assertEqual(store("drift_run", id="pending", version=VERSION), [])
        drain()
        drain()
        mail = [a.args for a in sender.call_args_list if a.args[0] == "V5 model drift detected"]
        self.assertEqual(len(mail), 1)
        self.assertIn("pH (PSI ", mail[0][1])
        self.assertNotIn("Private-", str(mail))
        self.assertEqual(store("drift_run", id=dataset, version=VERSION)["email"], "accepted")
        self.assertNotIn("monitoring", self.client.get(PUBLIC + "/" + dataset).json())
        self.assertEqual(self.client.get(ADMIN + "/" + dataset + "/quality").status_code, 401)
        with patch.dict(app.dependency_overrides, {require_admin: lambda: "admin"}):
            result = self.client.get(ADMIN + "/" + dataset + "/quality").json()
        self.assertEqual(result["automatic"]["email"], "accepted")
        self.assertEqual(result["monitoring"]["window_year"], 2026)

    @patch("notifications.deliver")
    def test_insufficient_or_withdrawn_dataset_does_not_send(self, sender):
        small = self.add("small", 99)
        withdrawn = self.add("withdrawn")
        self.assertEqual(sweep(), 2)
        self.assertEqual(store("drift_run", id=small, version=VERSION)["email"], "not_queued")
        store("review", id=withdrawn, status="rejected", expected="approved", summary=None)
        drain()
        drain()
        self.assertFalse(any(a.args[0] == "V5 model drift detected" for a in sender.call_args_list))
        self.assertEqual(store("drift_run", id=withdrawn, version=VERSION), [])
        self.assertEqual(store("mail_counts")["pending"], 0)

    def test_stale_approval_and_duplicate_cannot_queue(self):
        dataset = self.add()
        item = store("drift_pending", version=VERSION)[0]
        payload = dict(id=dataset, version=VERSION,
                       report={"high": ["pH"], "n": 101, "window_year": 2026})
        self.assertFalse(store("drift_record", reviewed_at="2000-01-01", **payload)["recorded"])
        self.assertTrue(store("drift_record", reviewed_at=item["reviewed_at"], **payload)["recorded"])
        self.assertFalse(store("drift_record", reviewed_at=item["reviewed_at"], **payload)["recorded"])

    def test_external_report_matches_frozen_model_and_counts(self):
        response = self.client.get("/api/ml/external-validation")
        self.assertEqual(response.status_code, 200)
        report = response.json()
        self.assertEqual(report["artifact_sha256"], hashlib.sha256(
            Path(__file__).with_name("nitrate-v5.json").read_bytes()).hexdigest())
        self.assertEqual(report["source"], "Central Ground Water Board (CGWB)")
        self.assertEqual((report["n"], report["positives"]), (158, 69))
        self.assertEqual(sum(map(sum, report["model"]["confusion"])), report["n"])
        self.assertEqual(sum(report["model"]["confusion"][1]), report["positives"])
        self.assertNotIn("latitude", json.dumps(report))
