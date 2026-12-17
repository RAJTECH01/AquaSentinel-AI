import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from feasibility import assess
from storage import acknowledge, queue, seed, snapshot


def reading(i, v, lat=12.1):
    flag = "review" if v == 1.5 else "above_conditional_limit"
    return dict(row=i, station="A", name="Example", district="Test", lat=lat,
                lon=78, date=f"2020-01-{i:02}", fluoride_mg_l=v, flag=flag)


class Pilot(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/"test.db"
        self.payload = dict(source="test", sha256="abc",
                            readings=[reading(1,1.5), reading(2,1.51)])
        seed(self.payload,self.path)

    def test_reimport(self):
        self.assertEqual(acknowledge(2,self.path),1)
        seed(self.payload,self.path)
        self.assertEqual(acknowledge(2,self.path),0)
        self.assertEqual(len(queue(path=self.path)),2)
        self.assertEqual(queue("exceedance",True,self.path),[])
        self.assertEqual(queue("review",True,self.path)[0]["kind"],"historical")

    def test_snapshot_change(self):
        with self.assertRaises(ValueError):
            seed(dict(self.payload,sha256="def"),self.path)

    def test_rollback(self):
        with self.assertRaises(ValueError):
            seed(dict(self.payload,readings=[reading(3,2),reading(2,3)]),self.path)
        self.assertEqual(len(snapshot(self.path)["readings"]),2)

    def test_span(self):
        self.assertEqual(assess([reading(1,2),reading(2,2,12.11)])["eligible"],0)

    def test_one_date(self):
        self.assertEqual(assess([reading(1,2)])["eligible"],0)

    def test_median(self):
        self.assertEqual(assess([reading(1,1.5),reading(2,1.5)])["positives"],[])
        self.assertEqual(assess(self.payload["readings"])["positive_cells"],1)
