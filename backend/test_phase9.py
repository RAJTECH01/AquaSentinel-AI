import json
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from drift import compare_distribution, reference, upload_monitor
from explain import extended
from main import app
from phase9 import forecast, sigmoid
from prediction import artifact, features


class PhaseNineChecks(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.sample = dict(
            station="Test", date="2025-07-09", latitude=12, longitude=78,
            EC=None, pH=7, NO3=30, chloride=None, fluoride=None, TDS=100,
        )

    def test_prediction_and_default(self):
        with patch("prediction.visits", return_value=[self.sample]):
            legacy = self.client.post("/api/predictions", json={"station": "Test"}).json()
            response = self.client.post("/api/predictions", json={"station": "Test", "model": "v5"})
        self.assertEqual(legacy["version"], "nitrate-v3")
        self.assertNotIn("probability", legacy)
        self.assertEqual(response.status_code, 200)
        result = response.json()
        self.assertEqual(result["version"], "nitrate-v5")
        self.assertTrue(result["research_only"])
        vector = extended(features([self.sample]), [self.sample])
        expected = forecast(artifact("v5"), vector)
        self.assertGreater(expected, 0)
        self.assertLess(expected, 1)
        self.assertAlmostEqual(result["probability"], expected, places=12)
        self.assertEqual(result["probability"], result["score"])
        self.assertEqual(result["predicted_exceedance"], expected >= result["cutoff"])
        explanation = result["explanation"]
        log_odds = explanation["baseline"] + sum(c["delta"] for c in explanation["contributions"])
        self.assertAlmostEqual(sigmoid(log_odds), expected, places=12)

    def test_calibration_report_and_windows(self):
        report = self.client.get("/api/ml/validation?model=v5").json()
        self.assertEqual(report["sha256"], artifact("v5")["sha256"])
        self.assertGreater(report["spec"]["calibration"][0], 0.0)
        self.assertEqual(report["spec"]["thresholds"][-1], artifact("v5")["cutoff"])
        for cohort, expected in (("temporal", 1026), ("station_disjoint", 276), ("followup", 22)):
            sample = report[cohort]
            self.assertEqual(sample["n"], expected)
            for model in ("hist", "xgboost", "raw", "v5"):
                result = sample["models"][model]
                self.assertEqual(sum(b["n"] for b in result["bins"]), expected)
                self.assertEqual(sum(map(sum, result["confusion"])), expected)
                self.assertEqual(sum(result["confusion"][1]), sample["positives"])
        windows = self.client.get("/api/ml/drift").json()["windows"]
        self.assertEqual(windows, report["drift"])
        self.assertEqual(windows["2024"]["features"]["pH"]["status"], "high")
        self.assertIsNone(windows["2025"]["features"]["score"]["psi"])

    def test_distribution_check_and_missingness(self):
        stations = [{"NO3": i} for i in range(120)]
        base = reference(stations, ["NO3"])
        same = compare_distribution(base, stations, ["NO3"])["features"]["NO3"]
        shifted = compare_distribution(base, [{"NO3": 500}] * 120, ["NO3"])["features"]["NO3"]
        sparse = compare_distribution(base, stations[:99] + [{}] * 21, ["NO3"])["features"]["NO3"]
        self.assertEqual(same["psi"], 0)
        self.assertEqual(shifted["status"], "high")
        self.assertEqual((sparse["status"], sparse["valid"], sparse["missing"]), ("insufficient", 99, 21))

    def test_approved_batch_outcomes_use_prior_visit_only(self):
        rows = []
        for i in range(100):
            origin = dict(self.sample, station=f"Private-{i}")
            rows += [origin, dict(origin, date="2025-07-10", NO3=80 if i % 2 else 10)]
        # A moved station and a target already within the published window are ineligible.
        moved = dict(self.sample, station="Private-X")
        old = dict(self.sample, station="Private-Y", date="2025-06-01")
        rows += [moved, dict(moved, date="2025-07-10", latitude=13), old,
                 dict(old, date="2025-07-09", NO3=80)]
        summary = upload_monitor(rows)
        later = summary["later_outcomes"]
        self.assertEqual(summary["n"], 102)
        self.assertEqual((later["n"], later["positives"]), (100, 50))
        self.assertAlmostEqual(later["observed"], 0.5)
        vector = extended(features([self.sample]), [self.sample])
        probability = forecast(artifact("v5"), vector)
        self.assertAlmostEqual(later["predicted"], probability)
        self.assertAlmostEqual(later["brier"], (probability**2 + (1-probability)**2)/2)
        self.assertNotIn("Private-", json.dumps(summary))
