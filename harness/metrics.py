"""MP 10 Scoring, Calibration & Contract-Verified Evaluation Harness."""
import deal
import numpy as np


@deal.pre(lambda cm: cm.ndim == 2 and cm.shape[0] == cm.shape[1] and np.all(cm >= 0))
@deal.post(lambda r: all(0.0 <= r[k] <= 1.0 for k in ("accuracy", "micro_f1", "macro_f1", "weighted_f1")))
def derive_prf_from_cm(cm: np.ndarray) -> dict:
    n = int(np.sum(cm))
    tp = np.diag(cm).astype(float)
    fp = np.sum(cm, axis=0) - tp
    fn = np.sum(cm, axis=1) - tp
    sup = np.sum(cm, axis=1).astype(float)
    prec = np.divide(tp, tp + fp, out=np.zeros_like(tp), where=(tp + fp) > 0)
    rec = np.divide(tp, tp + fn, out=np.zeros_like(tp), where=(tp + fn) > 0)
    f1 = np.divide(2 * prec * rec, prec + rec, out=np.zeros_like(tp), where=(prec + rec) > 0)
    tp_s, fp_s, fn_s = float(np.sum(tp)), float(np.sum(fp)), float(np.sum(fn))
    mp = tp_s / (tp_s + fp_s) if (tp_s + fp_s) > 0 else 0.0
    mr = tp_s / (tp_s + fn_s) if (tp_s + fn_s) > 0 else 0.0
    mf1 = (2 * mp * mr / (mp + mr)) if (mp + mr) > 0 else 0.0
    return {
        "n": n,
        "accuracy": float(tp_s / n) if n > 0 else 0.0,
        "micro_f1": float(mf1),
        "macro_f1": float(np.mean(f1)),
        "weighted_f1": float(np.sum(f1 * sup) / n) if n > 0 else 0.0,
        "per_class_precision": [float(x) for x in prec],
        "per_class_recall": [float(x) for x in rec],
        "per_class_f1": [float(x) for x in f1],
    }


@deal.pre(lambda probs, y_idx, n_bins=10: len(probs) == len(y_idx) and n_bins >= 2)
@deal.post(lambda r: 0.0 <= r <= 1.0)
def expected_calibration_error(probs: np.ndarray, y_idx: np.ndarray, n_bins: int = 10) -> float:
    confs = np.max(probs, axis=1)
    preds = np.argmax(probs, axis=1)
    accs = (preds == y_idx).astype(float)
    edges = np.linspace(0.0, 1.0, n_bins + 1)
    ece, n = 0.0, len(y_idx)
    for b in range(n_bins):
        lo, hi = edges[b], edges[b + 1]
        m = (confs >= lo) & (confs <= hi) if b == 0 else (confs > lo) & (confs <= hi)
        if np.any(m):
            ece += (np.sum(m) / n) * abs(float(np.mean(accs[m]) - np.mean(confs[m])))
    return float(min(max(ece, 0.0), 1.0))


@deal.post(lambda r: all(0.0 <= r[k] <= 1.0 for k in ("p_at_k", "recall_at_k", "mrr", "ndcg_at_k")))
def retrieval_metrics_at_k(rel_binary: list, total_relevant: int, k: int) -> dict:
    top = rel_binary[:k]
    hits = sum(1 for x in top if x > 0)
    mrr = next((1.0 / (i + 1) for i, x in enumerate(top) if x > 0), 0.0)
    dcg = sum((2**x - 1) / np.log2(i + 2) for i, x in enumerate(top))
    ideal = [1] * min(total_relevant, k) + [0] * max(0, k - total_relevant)
    idcg = sum((2**x - 1) / np.log2(i + 2) for i, x in enumerate(ideal))
    return {
        "p_at_k": hits / float(k),
        "recall_at_k": min(1.0, hits / float(max(total_relevant, 1))),
        "mrr": float(mrr),
        "ndcg_at_k": float(dcg / idcg) if idcg > 0 else 0.0,
    }


@deal.pre(lambda model, X, y, labels, grading_eligible=True: len(X) == len(y) and len(y) > 0)
@deal.post(lambda r: (
    all(0.0 <= r[k] <= 1.0 for k in ("accuracy", "micro_f1", "macro_f1", "weighted_f1", "ece_10", "ece_15"))
    and int(np.sum(r["confusion_matrix"])) == r["n"]
))
def evaluate(model, X: list, y: list, labels: list, grading_eligible: bool = True) -> dict:
    l2i = {l: i for i, l in enumerate(labels)}
    probs = np.asarray(model.predict_proba(X), dtype=float)
    pred_i = np.argmax(probs, axis=1)
    true_i = np.asarray([l2i[lbl] for lbl in y], dtype=int)
    cm = np.zeros((len(labels), len(labels)), dtype=int)
    for t, p in zip(true_i, pred_i):
        cm[t, p] += 1
    res = derive_prf_from_cm(cm)
    res.update({
        "ece_10": expected_calibration_error(probs, true_i, 10),
        "ece_15": expected_calibration_error(probs, true_i, 15),
        "confusion_matrix": cm.tolist(),
        "grading_eligible": bool(grading_eligible),
    })
    return res


def compute_graded_metric(model, X_gold: list, y_gold: list, labels: list) -> dict:
    return evaluate(model, X_gold, y_gold, labels, grading_eligible=True)


def compute_dev_metric(model, X_dev: list, y_dev: list, labels: list) -> dict:
    return evaluate(model, X_dev, y_dev, labels, grading_eligible=False)


def imbalance_counterexample() -> dict:
    yt = [0] * 16 + [1] * 2 + [2] * 2
    pa = [0] * 20
    pb = [0] * 11 + [1] * 5 + [2] * 4
    cma, cmb = np.zeros((3, 3), dtype=int), np.zeros((3, 3), dtype=int)
    for t, a, b in zip(yt, pa, pb):
        cma[t, a] += 1
        cmb[t, b] += 1
    ma, mb = derive_prf_from_cm(cma), derive_prf_from_cm(cmb)
    assert ma["accuracy"] > mb["accuracy"] and ma["macro_f1"] < mb["macro_f1"]
    return {"model_a": ma, "model_b": mb, "cm_a": cma.tolist(), "cm_b": cmb.tolist()}
