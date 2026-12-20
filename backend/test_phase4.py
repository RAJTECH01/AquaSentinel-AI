import csv
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException, Response
from fastapi.security import HTTPAuthorizationCredentials
import admin
from reports import csv_bytes, pdf_bytes, summary


class PhaseFour(unittest.TestCase):
    def test_login(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(admin,"KEY",Path(tmp)/"key"), \
                patch.dict(admin.os.environ, {"RENDER": "", "AQUA_ADMIN_SHA256": ""}):
            with self.assertRaises(HTTPException):
                admin.login(admin.Login(key="bad"),Response())
            admin.KEY.write_text("x"*44)
            with self.assertRaises(HTTPException):
                admin.login(admin.Login(key="bad"),Response())
            token=admin.login(admin.Login(key="x"*44),Response())["access_token"]
            auth=HTTPAuthorizationCredentials(scheme="Bearer",credentials=token)
            self.assertEqual(admin.require_admin(auth),token)
            admin.logout(token)
            with self.assertRaises(HTTPException):
                admin.require_admin(auth)

    def test_empty_exports(self):
        self.assertTrue(pdf_bytes(summary([],{})).startswith(b"%PDF"))
        self.assertEqual(len(list(csv.reader(io.StringIO(csv_bytes([]).decode("utf-8-sig"))))),1)

    def test_gaps(self):
        row=dict(source_id="A",id=1,collected_at="2022-01-01",parameter="NO3",
                 status="conflict",qualifier="conflict")
        a=summary([row],{})
        self.assertEqual((a["recorded"],a["slots"]),(0,1))
