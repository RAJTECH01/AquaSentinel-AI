import hashlib
import tempfile
import sqlite3
from pathlib import Path
from ci_browser import fixture
from precompute import prepare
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

    def test_build_cache_preserves_public_views_and_live_ack(self):
        path=Path(self.enterContext(tempfile.TemporaryDirectory()))/"fixture.db"
        db=sqlite3.connect(path)
        with db:
            fixture(db)
        db.close()
        for module in ("reports","intelligence","precompute"):
            self.enterContext(patch(module+".STATE",path))
        self.enterContext(patch("intelligence.configured",return_value=False))
        routes=["dashboard","state/insights","state/insights?points=true","state/alerts"]
        def read_all():
            return [self.client.get("/api/"+route).json() for route in routes]
        before=read_all()
        prepare()
        from intelligence import encoded_insights,ordered_flags
        from reports import cached_dashboard
        for cache in (encoded_insights,ordered_flags,cached_dashboard):
            cache.cache_clear()
        with patch("intelligence.readings",side_effect=AssertionError("unexpected scan")), \
             patch("reports.records",side_effect=AssertionError("unexpected scan")):
            self.assertEqual(read_all(),before)
        with patch.dict(app.dependency_overrides,{admin.require_admin:lambda:"admin"}):
            res=self.client.post("/api/admin/state-alerts/2/NO3/ack")
            self.assertEqual(res.json()["updated"],1)
        self.assertEqual(self.client.get("/api/state/alerts?pending=true").json()["total"],0)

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

    def test_streaming_limit_and_cors(self):
        origin = "https://aquasentinel-rajtech01.onrender.com"
        headers = {"Origin": origin, "Content-Type": "application/json"}
        for content in (b" " * 32769, iter([b" " * 16384, b" " * 16385])):
            response = self.client.post("/api/admin/login", content=content, headers=headers)
            self.assertEqual(response.status_code, 413)
            self.assertEqual(response.headers["cache-control"], "no-store")
            self.assertEqual(response.headers["access-control-allow-origin"], origin)
        valid = b'{"key":"local-only"}'.ljust(32768)
        result = self.client.post("/api/admin/login", content=iter([valid[:20], valid[20:]]),
                                  headers=headers)
        self.assertEqual(result.status_code, 200)

    def test_expired_session_cannot_access_reports(self):
        token = self.login("local-only").json()["access_token"]
        admin.sessions[token] = 0
        response = self.client.get("/api/reports/export?format=pdf",
                                   headers={"Authorization": "Bearer " + token})
        self.assertEqual(response.status_code, 401)
        self.assertNotIn(token, admin.sessions)
        self.assertEqual(response.headers["cache-control"], "no-store")

    def test_render_requires_configured_admin(self):
        with patch.dict(os.environ, {"RENDER": "true", "AQUA_ADMIN_SHA256": ""}), \
                patch.object(admin, "KEY") as key:
            key.is_file.return_value = True
            self.assertEqual(self.login("local-only").status_code, 503)
            key.read_bytes.assert_not_called()

    def test_location_queries_are_not_cached_by_clients(self):
        with patch("reports.ready"), patch("reports.compare", return_value={"ranked": []}):
            response = self.client.get("/api/state/sources/compare?lat=13&lon=80")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["cache-control"], "no-store")

    def test_cached_sources_and_nearby_results(self):
        path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "fixture.db"
        db = sqlite3.connect(path)
        with db:
            fixture(db)
            # A later reading at a different site location supersedes the nearby one.
            db.execute("INSERT INTO samples VALUES(3, 'TNGWOB10002', '2023-12-31', 'West', 11, 77, '3')")
        db.close()
        self.enterContext(patch("reports.STATE", path))
        endpoint = "/api/state/sources"
        first = self.client.get(endpoint)
        self.assertEqual(len(first.json()), 2)
        with patch("reports.get_rows", side_effect=AssertionError("repeated source scan")):
            self.assertEqual(self.client.get(endpoint).content, first.content)
        endpoint += "/compare?year=2023&radius_km=5"
        nearby = self.client.get(endpoint + "&lat=13&lon=80.2").json()
        self.assertEqual([r["source_id"] for r in nearby["ranked"]], ["TNGWOB10001"])
        far = self.client.get(endpoint + "&lat=9&lon=78").json()
        self.assertEqual(far["ranked"] + far["unranked"], [])
