import unittest
from audit import parse_date, screen


class AuditTests(unittest.TestCase):
    def test_dates(self):
        self.assertEqual(parse_date("08-Jan-21"), parse_date("08-01-2021"))

    def test_conflict_breaks_sequence(self):
        events = {"A": {parse_date(f"01-0{i}-2022"): {"NO3": v}
                        for i, v in enumerate([{20}, {30, 90}, {80}], 1)}}
        self.assertEqual(screen(events,"NO3",45)["all_recorded"]["development"]["pairs"], 0)

    def test_target_date_and_boundary(self):
        events = {"A": {parse_date("01-07-2022"): {"NO3": {45}},
                        parse_date("01-01-2023"): {"NO3": {46}}}}
        result = screen(events,"NO3",45)["all_recorded"]
        self.assertEqual(result["development"]["pairs"], 0)
        self.assertEqual(result["holdout"]["rises"], 1)
