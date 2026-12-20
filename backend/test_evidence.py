import unittest
from datetime import date

from fastapi.testclient import TestClient

from evidence import catalog, format_source
from main import app


class PublicEvidenceChecks(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def test_municipal_tap_preserves_exact_sample_and_gaps(self):
        response = self.client.get("/api/public-evidence/vellore-old-town-tap")
        self.assertEqual(response.status_code, 200)
        source = response.json()
        self.assertEqual((source["label"], source["sample_id"]), ("Old town Tap", "61822"))
        self.assertEqual((source["collected_on"], source["tested_on"]), ("2019-09-18", None))
        self.assertTrue(source["report"]["url"].endswith("#page=6"))
        nitrate = next(item for item in source["results"] if item["parameter"] == "NO3")
        self.assertEqual(nitrate, {"parameter": "NO3", "value": 7, "unit": "mg/L"})
        self.assertIn("fecal_coliform", source["evidence_gaps"])
        self.assertEqual(source["access_status"], "unverified")
        self.assertEqual(source["safety_status"], "unverified")
        self.assertNotIn("latitude", source)

    def test_claims_stay_on_the_reported_sample(self):
        source = self.client.get("/api/public-evidence/kottakuppam-irular-colony-ii").json()
        self.assertIsNone(source["collected_on"])
        self.assertEqual(source["tested_on"], "2024-07-15")
        self.assertEqual(source["sample_id"], "697")
        self.assertIn("ecoli", source["evidence_gaps"])
        self.assertEqual(source["review_note"], "summary_ph_conflict")
        values = {item["parameter"]:item["value"] for item in source["results"]}
        self.assertEqual(values["pH"], 6.15)
        self.assertEqual(values["fecal_coliform"], 0)
        self.assertEqual(self.client.get("/api/public-evidence/TNGWOB10001").status_code, 404)
        self.assertEqual(self.client.get("/api/public-evidence/vellore-old").status_code, 404)

    def test_lab_fallback_and_exact_district_filter(self):
        data = self.client.get("/api/public-evidence?district=Krishnagiri").json()
        self.assertEqual(data["sources"], [])
        self.assertEqual([lab["district"] for lab in data["labs"]], ["Krishnagiri"])
        self.assertEqual(data["lab_locator"], "https://ejalshakti.gov.in/WQMIS/Main/location_lab")
        empty = self.client.get("/api/public-evidence?district=Chennai").json()
        self.assertEqual((empty["sources"], empty["labs"]), ([], []))
        self.assertEqual(empty["lab_locator"], data["lab_locator"])
        district = self.client.get("/api/public-evidence?district=Viluppuram").json()
        self.assertEqual({row["district"] for row in district["sources"]}, {"Villupuram"})

    def test_catalog_has_distinct_reviewed_locations(self):
        data = catalog()
        sources = data["sources"]
        self.assertEqual(len({r["id"] for r in sources}), len(sources))
        self.assertEqual(len({(r["report"], r["sample_id"]) for r in sources}), len(sources))
        for row in sources:
            public = format_source(row, data["reports"], date(2026, 12, 20))
            self.assertRegex(public["report"]["sha256"], r"^[a-f0-9]{64}$")
            self.assertEqual(public["evidence_status"], "historical")
