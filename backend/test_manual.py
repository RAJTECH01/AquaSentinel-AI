import unittest
from fastapi import HTTPException
from main import Observation, screen_sample


class ManualScreening(unittest.TestCase):
    def test_empty_and_null(self):
        for payload in ({}, {"NO3": Observation(value=None, unit="mg/L")}):
            with self.assertRaises(HTTPException) as exc:
                screen_sample(payload)
            self.assertEqual(exc.exception.status_code, 422)

    def test_zero_is_measured(self):
        results = screen_sample({"fluoride": Observation(value=0, unit="mg/L")})["results"]
        self.assertEqual(results["fluoride"]["status"], "within_acceptable")
        self.assertEqual(results["chloride"]["status"], "missing")
