import unittest
from assessment import classify, evaluate


class Assessment(unittest.TestCase):
    def test_bounds(self):
        for key, top, ceiling in [("TDS",500,2000),("fluoride",1,1.5),("chloride",250,1000)]:
            self.assertEqual(classify(key,top,"mg/L"),"within_acceptable")
            self.assertEqual(classify(key,ceiling,"mg/L"),"above_acceptable_conditional_range")
            self.assertEqual(classify(key,ceiling+.01,"mg/L"),"outside_limit")

    def test_no_relaxation(self):
        for v in [6.5,8.5]:
            self.assertEqual(classify("pH",v,"unitless"),"within_acceptable")
        for v in [6.49,8.51]:
            self.assertEqual(classify("pH",v,"unitless"),"outside_limit")
        self.assertEqual(classify("NO3",45,"mg/L"),"within_acceptable")
        self.assertEqual(classify("NO3",45.01,"mg/L"),"outside_limit")

    def test_missing(self):
        self.assertEqual(evaluate([])["results"]["NO3"]["status"],"missing")
        self.assertEqual(classify("NO3",20,"mg/L as N"),"invalid")
        self.assertEqual(classify("EC",350,"uS/cm"),"informational")

