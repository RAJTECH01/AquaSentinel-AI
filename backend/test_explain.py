import math
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from main import app
from explain import GROUPS, NAMES, explain, extended
from prediction import artifact, features, score


class ModelChecks(unittest.TestCase):
    def setUp(self):
        self.client=TestClient(app)
        self.addCleanup(self.client.close)
        self.row=dict(station="TN",date="2023-01-01",latitude=12,longitude=78,
                      EC=None,pH=7,NO3=10,chloride=None,fluoride=None,TDS=100)

    def test_training_features(self):
        rows=[self.row,dict(self.row,date="2023-07-01",NO3=50)]
        v=extended(features(rows),rows)
        self.assertEqual(len(v),len(NAMES))
        self.assertEqual(v[18:20],[10,10])
        self.assertIsNone(v[21])
        self.assertEqual(v[22],0.5)
        self.assertEqual(sorted(sum(GROUPS.values(),[])),list(range(len(NAMES))))

    def test_both_versions(self):
        with patch("prediction.visits",return_value=[self.row]):
            for model in ["v3","v4"]:
                body={"station":"TN"}
                if model=="v4":
                    body["model"]=model
                response=self.client.post("/api/predictions",json=body)
                self.assertEqual(response.status_code,200)
                result=response.json()
                self.assertEqual(result["version"],"nitrate-"+model)
                self.assertTrue(result["research_only"])
                info=result["explanation"]
                contributions=info["contributions"]
                total=info["baseline"]+sum(c["delta"] for c in contributions)
                self.assertAlmostEqual(1/(1+math.exp(-total)),result["score"],places=12)
                self.assertGreaterEqual(abs(contributions[0]["delta"]),abs(contributions[-1]["delta"]))
            invalid=self.client.post("/api/predictions",json={"station":"TN","model":"v99"})
            self.assertEqual(invalid.status_code,422)

    def test_missing_branch(self):
        model=dict(bias=0,trees=[[[0,2,True,1,2],[-1],[1]]],means=[[0,-1,1]])
        for value,target in [(None,-1),(2,-1),(3,1)]:
            self.assertEqual(explain(model,[value])["raw_score"],target)
            self.assertAlmostEqual(score(model,[value]),1/(1+math.exp(-target)))

    def test_validation_report(self):
        report=self.client.get("/api/ml/validation").json()
        self.assertEqual(report["n"],report["audit"]["2024"]+report["audit"]["2025"])
        for k in ("baseline","v3","v4"):
            matrix=report[k]["confusion"]
            self.assertEqual(sum(map(sum,matrix)),report["n"])
            self.assertEqual(sum(matrix[1]),report["positives"])
        self.assertEqual(report["selection"]["cutoff"],artifact("v4")["cutoff"])
        self.assertEqual(len(report["importance"]["v4"]),len(GROUPS))
        self.assertLess(report["station_disjoint"]["n"],report["n"])
