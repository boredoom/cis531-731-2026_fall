import unittest, deal, numpy as np
from sklearn.metrics import f1_score, accuracy_score
from harness import (
    derive_prf_from_cm, retrieval_metrics_at_k, evaluate,
    compute_dev_metric, imbalance_counterexample,
)


class DummyModel:
    labels = ["A", "B", "C", "D"]

    def predict_proba(self, X):
        raw = np.random.RandomState(0).uniform(0.05, 1.0, size=(len(X), 4))
        return raw / raw.sum(axis=1, keepdims=True)


class BadProbModel:
    labels = ["A", "B"]

    def predict_proba(self, X):
        return np.array([[0.8, 0.5] for _ in X])


class TestMP10Harness(unittest.TestCase):
    def test_hand_derivations_match_sklearn(self):
        yt, yp = [0, 0, 1, 1, 2, 2, 3, 0, 1, 3], [0, 1, 1, 1, 2, 0, 3, 0, 2, 3]
        cm = np.zeros((4, 4), dtype=int)
        for t, p in zip(yt, yp):
            cm[t, p] += 1
        d = derive_prf_from_cm(cm)
        self.assertAlmostEqual(d["accuracy"], accuracy_score(yt, yp))
        self.assertAlmostEqual(d["macro_f1"], f1_score(yt, yp, average="macro"))
        self.assertAlmostEqual(d["weighted_f1"], f1_score(yt, yp, average="weighted"))

    def test_3arg_evaluate_and_simplex_contract(self):
        ce = imbalance_counterexample()
        self.assertGreater(ce["model_a"]["accuracy"], ce["model_b"]["accuracy"])
        self.assertLess(ce["model_a"]["macro_f1"], ce["model_b"]["macro_f1"])
        X = [f"x{i}" for i in range(12)]
        y = [["A", "B", "C", "D"][i % 4] for i in range(12)]
        g = evaluate(DummyModel(), X, y)
        dv = compute_dev_metric(DummyModel(), X, y)
        self.assertTrue(g["grading_eligible"] and not dv["grading_eligible"])
        with self.assertRaises(deal.PreContractError):
            evaluate(BadProbModel(), ["x0", "x1"], ["A", "B"])
        self.assertAlmostEqual(retrieval_metrics_at_k([1, 0, 1, 0, 0], 4, 5)["p_at_k"], 0.4)


if __name__ == "__main__":
    unittest.main()
