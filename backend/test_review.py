import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException
from fastapi.testclient import TestClient
from admin import require_admin
from main import app
from datasets import COLUMNS
from notifications import drain
from cloud import store

CSV = ",".join(COLUMNS)+"\nHiddenID,2024-04-05,12,78,300,7,240,51,7,\n"
ADMIN="/api/admin/datasets"
PUBLIC="/api/dashboard/uploads"


class ReviewTests(unittest.TestCase):
    def setUp(self):
        folder=self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch("cloud.LOCAL",Path(folder)/"test.sqlite"))
        self.enterContext(patch("cloud.configured",return_value=False))
        self.enterContext(patch.dict(os.environ,{"RESEND_API_KEY":"","AQUA_NOTIFY_TO":"test@example.org"}))
        self.client=TestClient(app)
        self.addCleanup(self.client.close)

    def upload(self):
        res=self.client.post(ADMIN+"?filename=private.csv&preview=false",content=CSV,
                             headers={"Content-Type":"text/csv"})
        self.assertEqual(res.status_code,200)
        return res.json()["id"]

    def test_review(self):
        for path in [ADMIN+"/anything/review","/api/admin/notifications/test"]:
            self.assertEqual(self.client.post(path,json={}).status_code,401)
        with patch.dict(app.dependency_overrides,{require_admin:lambda:"admin"}):
            digest=self.upload()
            self.assertEqual(self.client.get(PUBLIC).json(),[])
            self.assertEqual(self.client.get(PUBLIC+"/"+digest).status_code,404)
            decision=ADMIN+"/"+digest+"/review"
            report=self.client.get(ADMIN+"/"+digest+"/preview").json()
            self.assertEqual(report["status"]["outside_limit"],1)
            self.assertEqual(report["status"]["missing"],1)
            body=dict(expected="pending",status="approved")
            self.assertEqual(self.client.post(decision,json=body).status_code,200)
            self.assertEqual(self.client.post(decision,json=body).status_code,409)
        self.assertEqual(self.client.post(decision,json=body).status_code,401)
        listing=self.client.get(PUBLIC)
        self.assertEqual(len(listing.json()),1)
        self.assertNotIn("private.csv",listing.text)
        summary=self.client.get(PUBLIC+"/"+digest)
        self.assertEqual(summary.json(),report)
        self.assertNotIn("HiddenID",summary.text)
        self.assertNotIn("latitude",summary.text)
        with patch.dict(app.dependency_overrides,{require_admin:lambda:"admin"}):
            self.client.post(decision,json=dict(expected="approved",status="rejected"))
            self.assertEqual(self.client.get(PUBLIC+"/"+digest).status_code,404)
            self.assertEqual(self.client.get(ADMIN).json()[0]["status"],"rejected")

    @patch("notifications.deliver")
    def test_queue(self,send):
        with patch.dict(app.dependency_overrides,{require_admin:lambda:"admin"}):
            digest=self.upload()
            self.upload()
            self.client.post(ADMIN+"/"+digest+"/review",json=dict(expected="pending",status="approved"))
        drain()
        send.assert_not_called()
        self.assertEqual(store("mail_counts")["pending"],2)
        with patch.dict(os.environ,{"RESEND_API_KEY":"mock"}):
            drain()
            drain()
        self.assertEqual(send.call_count,2)
        self.assertIn("outside selected limits: 1",send.call_args.args[1])
        self.assertNotIn("HiddenID",str(send.call_args_list))
        self.assertEqual(store("mail_counts")["sent"],2)

    @patch("notifications.urlopen")
    def test_provider_recipient(self,request):
        with patch.dict(app.dependency_overrides,{require_admin:lambda:"admin"}):
            endpoint="/api/admin/notifications/test"
            self.assertEqual(self.client.post(endpoint).status_code,503)
            request.assert_not_called()
            with patch.dict(os.environ,{"RESEND_API_KEY":"mock"}):
                request.return_value.__enter__.return_value.read.return_value=b'{"id":"mock-accepted"}'
                self.assertEqual(self.client.post(endpoint,json={"to":"wrong@example.org"}).status_code,200)
                body=request.call_args.args[0].data
                self.assertIn(b"test@example.org",body)
                self.assertNotIn(b"wrong@example.org",body)
                self.assertNotIn(b"mock",body)

    def test_lease(self):
        with patch.dict(app.dependency_overrides,{require_admin:lambda:"admin"}):
            self.upload()
        with patch.dict(os.environ,{"RESEND_API_KEY":"mock"}), patch(
                "notifications.deliver",side_effect=HTTPException(502)) as send:
            with self.assertLogs("aquasentinel.mail",level="WARNING"):
                drain()
            drain()
            self.assertEqual(send.call_count,1)
            self.assertEqual(store("mail_counts")["pending"],1)
