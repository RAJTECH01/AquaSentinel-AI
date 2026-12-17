import unittest
from ranking import rank
from assessment import LIMITS
from multi import UNITS


def group(code, nitrate, date="2023-01-01", lat=12):
    values = dict(pH=7, NO3=nitrate, TDS=300, chloride=100, fluoride=.5)
    return [dict(id=code, source_id=code, name=code, district="demo", collected_at=date,
                 latitude=lat, longitude=78, parameter=k, value=values[k], unit=UNITS[k])
            for k in LIMITS]


class Ranking(unittest.TestCase):
    def test_order(self):
        groups = [group("A",46),group("B",30),group("C",30,"2023-06-01",12.01),
                  group("D",None),group("E",20,lat=13)]
        result = rank(groups,12,78,25,10,2023)
        self.assertEqual([x["source_id"] for x in result["ranked"]],["C","B","A"])
        self.assertEqual(result["unranked"][0]["missing"],["NO3"])
        self.assertEqual(result["safety"],"unverified")

    def test_empty(self):
        self.assertEqual(rank([],12,78,25,10,2023)["ranked"],[])
