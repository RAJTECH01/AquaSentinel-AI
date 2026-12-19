import hashlib
import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

import admin
from main import app


class Protections(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {
            "AQUA_ADMIN_SHA256": hashlib.sha256(b"local-only").hexdigest()
        }))
        self.enterContext(patch.dict(admin.failures,clear=True))
        self.enterContext(patch.dict(admin.sessions,clear=True))
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def login(self,key):
        return self.client.post("/api/admin/login",json={"key":key})

    def test_temporary_limit(self):
        for _ in range(admin.MAX_FAILURES):
            self.assertEqual(self.login("incorrect").status_code,401)
        response=self.login("local-only")
        self.assertEqual(response.status_code,429)
        self.assertIn("retry-after",response.headers)
        with patch("admin.time",wraps=admin.time) as clock:
            clock.monotonic.return_value=next(iter(admin.failures.values()))[1]+1
            self.assertEqual(self.login("local-only").status_code,200)

    def test_private_responses(self):
        for path in ("admin/datasets","admin/notifications","reports/export?format=csv",
                     "reports/export?format=pdf"):
            response=self.client.get("/api/"+path)
            self.assertEqual(response.status_code,401)
            self.assertEqual(response.headers["cache-control"],"no-store")
        value="private-test-value"*32
        response=self.login(value)
        self.assertEqual(response.status_code,422)
        self.assertNotIn(value,response.text)
        self.assertEqual(self.login("x"*33000).status_code,413)

    def test_lifecycle(self):
        response=self.login("local-only")
        self.assertEqual(response.headers["cache-control"],"no-store")
        header={"Authorization":"Bearer "+response.json()["access_token"]}
        for code in [200,401]:
            result=self.client.post("/api/admin/logout",headers=header)
            self.assertEqual(result.status_code,code)

    def test_cors_and_headers(self):
        origin="https://aquasentinel-rajtech01.onrender.com"
        for site in (origin,"https://example.invalid"):
            res=self.client.options("/api/admin/login",headers={"Origin":site,
                "Access-Control-Request-Method":"POST","Access-Control-Request-Headers":"Content-Type"})
            self.assertEqual(res.headers.get("access-control-allow-origin"),origin if site==origin else None)
        res=self.client.get("/api/ml/validation",headers={"Accept-Encoding":"gzip"})
        self.assertEqual(res.headers["content-encoding"],"gzip")
        self.assertEqual(res.headers["x-content-type-options"],"nosniff")
        self.assertEqual(res.headers["x-frame-options"],"DENY")
