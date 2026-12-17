import unittest
from fluoride import classify

class TestFlags(unittest.TestCase):
    def test_boundaries(self):
        for x, expected in [(1,"within_fluoride_benchmark"),(1.01,"review"),(1.50,"review"),(1.51,"above_conditional_limit")]:
            with self.subTest(x=x):
                self.assertEqual(classify(x),expected)
    def test_missing(self):
        self.assertEqual(classify(None),"not_tested")
    def test_conflict(self):
        self.assertEqual(classify(0.5,quarantined=True),"quarantined")
    def test_invalid(self):
        for x in [-1, float("nan"), float("inf"),True,""]:
            with self.assertRaises(ValueError):
                classify(x)
    def test_units(self):
        with self.assertRaises(ValueError):
            classify(1,"ug/L")

if __name__ == "__main__":
    unittest.main()
