import unittest
import numpy as np
from sklearn.metrics import f1_score, accuracy_score
from harness import (
    derive_prf_from_cm,
    expected_calibration_error,
    retrieval_metrics_at_k,
    evaluate,
    compute_graded_metric,
    compute_dev_metric,
    imbalance_counterexample,
)


class DummyModel:
    def predict_proba(self, X):
        rng = np.random.RandomState(0)
        raw = rng.uniform(0.05, 1.0, size=(len(X), 4))
        return raw / raw.sum(axis=1, keepdims=True)


class TestMP10Harness(unittest.TestCase):
    def test_hand_derivations_match_sklearn(self):
        yt = [0, 0, 1, 1, 2, 2, 3, 0, 1, 3]
        yp = [0, 1, 1, 1, 2, 0, 3, 0, 2, 3]
        cm = np.zeros((4, 4), dtype=int)
        for t, p in zip(yt, yp):
            cm[t, p] += 1
        d = derive_prf_from_cm(cm)
        self.assertAlmostEqual(d["accuracy"], accuracy_score(yt, yp))
        self.assertAlmostEqual(d["micro_f1"], f1_score(yt, yp, average="micro"))
        self.assertAlmostEqual(d["macro_f1"], f1_score(yt, yp, average="macro"))
        self.assertAlmostEqual(d["weighted_f1"], f1_score(yt, yp, average="weighted"))

    def test_imbalance_inversion(self):
        ce = imbalance_counterexample()
        self.assertGreater(ce["model_a"]["accuracy"], ce["model_b"]["accuracy"])
        self.assertLess(ce["model_a"]["macro_f1"], ce["model_b"]["macro_f1"])

    def test_evaluate_contracts_and_source_flags(self):
        lbls = ["A", "B", "C", "D"]
        X = [f"x{i}" for i in range(12)]
        y = [lbls[i % 4] for i in range(12)]
        g = compute_graded_metric(DummyModel(), X, y, lbls)
        dv = compute_dev_metric(DummyModel(), X, y, lbls)
        self.assertTrue(g["grading_eligible"])
        self.assertFalse(dv["grading_eligible"])
        self.assertEqual(int(np.sum(g["confusion_matrix"])), 12)
        r = retrieval_metrics_at_k([1, 0, 1, 0, 0], total_relevant=4, k=5)
        self.assertAlmostEqual(r["p_at_k"], 0.4)
        self.assertAlmostEqual(r["recall_at_k"], 0.5)
        self.assertAlmostEqual(r["mrr"], 1.0)


if __name__ == "__main__":
    unittest.main()
