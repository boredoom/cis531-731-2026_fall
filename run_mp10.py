"""MP 10 Pipeline: Interpretability, Calibration, Paired Inference & Power."""
import json
import numpy as np
import faiss
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy.optimize import minimize_scalar
from scipy.special import softmax
from scipy.stats import binomtest
from sentence_transformers import SentenceTransformer

from classifiers import (
    EmbeddingPrototypeClassifier,
    FixedDemonstrationLLMClassifier,
    LABELS,
    LABEL_TO_IDX,
    IDX_TO_LABEL,
)
from harness import (
    derive_prf_from_cm,
    expected_calibration_error,
    retrieval_metrics_at_k,
    compute_graded_metric,
    compute_dev_metric,
    imbalance_counterexample,
)

SEED = 42
rng = np.random.RandomState(SEED)


class FAISSRAGClassifier:
    def __init__(self, encoder, index, ex_labels, k=5, temp=0.08):
        self.encoder = encoder
        self.index = index
        self.ex_labels = ex_labels
        self.k = k
        self.temp = temp

    def logits_from_vecs(self, q_vecs):
        sims, idxs = self.index.search(q_vecs, self.k)
        lg = np.zeros((len(q_vecs), len(LABELS)), dtype=np.float64)
        for i in range(len(q_vecs)):
            for r_i, ex_i in enumerate(idxs[i]):
                lg[i, LABEL_TO_IDX[self.ex_labels[ex_i]]] += max(float(sims[i, r_i]), 1e-4)
        return lg / self.temp, sims, idxs

    def raw_logits(self, texts):
        q = self.encoder.encode(texts, batch_size=64, normalize_embeddings=True).astype(np.float32)
        return self.logits_from_vecs(q)

    def predict_proba(self, texts):
        lg, _, _ = self.raw_logits(texts)
        return softmax(lg, axis=1)


def benjamini_hochberg(pvals, alpha=0.05):
    p = np.asarray(pvals, dtype=float)
    m = len(p)
    order = np.argsort(p)
    ranked = p[order]
    adj = np.empty(m, dtype=float)
    rmin = 1.0
    for i in range(m - 1, -1, -1):
        rmin = min(rmin, min(1.0, ranked[i] * m / (i + 1)))
        adj[i] = rmin
    out = np.empty(m, dtype=float)
    out[order] = adj
    return out.tolist(), (out <= alpha).tolist()


def quick_macro_f1(t, p, n_cls):
    cm = np.bincount(t * n_cls + p, minlength=n_cls * n_cls).reshape(n_cls, n_cls)
    tp = np.diag(cm).astype(float)
    fp, fn = cm.sum(axis=0) - tp, cm.sum(axis=1) - tp
    pr = np.divide(tp, tp + fp, out=np.zeros_like(tp), where=(tp + fp) > 0)
    rc = np.divide(tp, tp + fn, out=np.zeros_like(tp), where=(tp + fn) > 0)
    f1 = np.divide(2 * pr * rc, pr + rc, out=np.zeros_like(tp), where=(pr + rc) > 0)
    return float(np.mean(f1))


def paired_bootstrap_f1(yt, pa, pb, n_cls, B=10000, seed=42):
    r = np.random.RandomState(seed)
    n = len(yt)
    obs = quick_macro_f1(yt, pa, n_cls) - quick_macro_f1(yt, pb, n_cls)
    diffs = np.empty(B, dtype=float)
    for b in range(B):
        ix = r.randint(0, n, size=n)
        diffs[b] = quick_macro_f1(yt[ix], pa[ix], n_cls) - quick_macro_f1(yt[ix], pb[ix], n_cls)
    lo, hi = float(np.percentile(diffs, 2.5)), float(np.percentile(diffs, 97.5))
    pv = float(2.0 * min(np.mean(diffs <= 0.0), np.mean(diffs >= 0.0)))
    return {"delta_f1": obs, "ci_95": [lo, hi], "p_value": max(pv, 1.0 / B)}


def exact_mcnemar(yt, pa, pb):
    ca, cb = (pa == yt), (pb == yt)
    n11, n10 = int(np.sum(ca & cb)), int(np.sum(ca & ~cb))
    n01, n00 = int(np.sum(~ca & cb)), int(np.sum(~ca & ~cb))
    disc = n10 + n01
    pv = float(binomtest(min(n10, n01), disc, 0.5).pvalue) if disc > 0 else 1.0
    return {"table": [[n11, n10], [n01, n00]], "a_only": n10, "b_only": n01, "p_value": pv}

print("[1/5] Loading MP 9 gold, exemplar, and silver datasets...")
gold = [json.loads(x) for x in open("gold_adjudicated.jsonl")]
exemplars = [json.loads(x) for x in open("mp9_exemplar_pool.jsonl")]
silver = [json.loads(x) for x in open("silver_labeled.jsonl")]

X_gold = [r["text"] for r in gold]
y_gold = [r["label"] for r in gold]
y_gold_i = np.asarray([LABEL_TO_IDX[l] for l in y_gold], dtype=int)
n_cls = len(LABELS)

enc = SentenceTransformer("all-mpnet-base-v2")
ex_texts = [r["text"] for r in exemplars]
ex_labels = [r["label"] for r in exemplars]
ex_embs = enc.encode(ex_texts, batch_size=64, normalize_embeddings=True).astype(np.float32)
f_idx = faiss.IndexFlatIP(ex_embs.shape[1])
f_idx.add(ex_embs)

fixed_demos = [next(r for r in exemplars if r["label"] == l) for l in LABELS]
m_base = FixedDemonstrationLLMClassifier(enc, seed=SEED)
m_base.fit(fixed_demos)
m_proto = EmbeddingPrototypeClassifier(enc, temperature=0.1)
m_proto.fit(exemplars)
m_rag3 = FAISSRAGClassifier(enc, f_idx, ex_labels, k=3, temp=0.08)
m_rag5 = FAISSRAGClassifier(enc, f_idx, ex_labels, k=5, temp=0.08)
m_rag10 = FAISSRAGClassifier(enc, f_idx, ex_labels, k=10, temp=0.08)

graded_rag5 = compute_graded_metric(m_rag5, X_gold, y_gold, LABELS)
graded_base = compute_graded_metric(m_base, X_gold, y_gold, LABELS)
graded_proto = compute_graded_metric(m_proto, X_gold, y_gold, LABELS)

q_gold = enc.encode(X_gold, batch_size=64, normalize_embeddings=True).astype(np.float32)
_, top10_idx = f_idx.search(q_gold, 10)
ret_summary = {}
for k in (3, 5, 10):
    rk = [
        retrieval_metrics_at_k(
            [1 if ex_labels[j] == tl else 0 for j in top10_idx[i]],
            sum(1 for l in ex_labels if l == tl),
            k,
        )
        for i, tl in enumerate(y_gold)
    ]
    ret_summary[str(k)] = {
        m: round(float(np.mean([x[m] for x in rk])), 4)
        for m in ("p_at_k", "recall_at_k", "mrr", "ndcg_at_k")
    }

print("[2/5] Running 30-repeat permutation importance & local explanations...")
parts = np.asarray(
    [([s.strip() for s in t.split("|")] + ["", "", ""])[:3] for t in X_gold],
    dtype=object,
)
base_f1 = graded_rag5["macro_f1"]
fnames = ["Artist_Entity_Cue", "RYM_Genre_Taxonomy", "Trope_Descriptor_Text"]
perm_imp = {}
for ci, fname in enumerate(fnames):
    batch_txts = []
    for _ in range(30):
        sh = parts.copy()
        sh[:, ci] = sh[rng.permutation(len(X_gold)), ci]
        batch_txts.extend([" | ".join(r) for r in sh])
    b_vecs = enc.encode(batch_txts, batch_size=128, normalize_embeddings=True).astype(np.float32)
    drops = []
    for rep in range(30):
        lg_r, _, _ = m_rag5.logits_from_vecs(b_vecs[rep * 50 : (rep + 1) * 50])
        p_r = np.argmax(lg_r, axis=1)
        drops.append(base_f1 - quick_macro_f1(y_gold_i, p_r, n_cls))
    perm_imp[fname] = {
        "mean_f1_drop": round(float(np.mean(drops)), 4),
        "std_f1_drop": round(float(np.std(drops)), 4),
        "n_repeats": 30,
    }

lg5, sims5, idxs5 = m_rag5.logits_from_vecs(q_gold)
probs_pre = softmax(lg5, axis=1)
preds5_i = np.argmax(probs_pre, axis=1)
mis_ex = []
for i in range(len(X_gold)):
    if preds5_i[i] != y_gold_i[i]:
        nbrs = [
            {
                "ex_id": exemplars[int(idxs5[i, r])]["id"],
                "label": ex_labels[int(idxs5[i, r])],
                "cosine": round(float(sims5[i, r]), 4),
            }
            for r in range(5)
        ]
        mis_ex.append({
            "gold_id": gold[i]["id"],
            "true_label": y_gold[i],
            "predicted_label": IDX_TO_LABEL[int(preds5_i[i])],
            "confidence": round(float(np.max(probs_pre[i])), 4),
            "top5_neighbors": nbrs,
        })

print("[3/5] Fitting Temperature Scaling & plotting reliability diagram...")
ex_s, ex_id = f_idx.search(ex_embs, 6)
ex_lg = np.zeros((len(exemplars), n_cls), dtype=np.float64)
ex_yi = np.asarray([LABEL_TO_IDX[l] for l in ex_labels], dtype=int)
for i in range(len(exemplars)):
    for r in range(1, 6):
        ex_lg[i, LABEL_TO_IDX[ex_labels[ex_id[i, r]]]] += max(float(ex_s[i, r]), 1e-4)
ex_lg /= 0.08

T_opt = float(
    minimize_scalar(
        lambda T: -float(
            np.mean(np.log(np.clip(softmax(ex_lg / T, axis=1)[np.arange(len(ex_yi)), ex_yi], 1e-12, 1.0)))
        ),
        bounds=(0.2, 15.0),
        method="bounded",
    ).x
)
probs_post = softmax(lg5 / T_opt, axis=1)
ece10_pre = expected_calibration_error(probs_pre, y_gold_i, 10)
ece15_pre = expected_calibration_error(probs_pre, y_gold_i, 15)
ece10_post = expected_calibration_error(probs_post, y_gold_i, 10)
ece15_post = expected_calibration_error(probs_post, y_gold_i, 15)

fig, ax = plt.subplots(figsize=(6, 4.5))
ax.plot([0, 1], [0, 1], "k--", label="Perfect Calibration")
for nm, pm, cl in [("Uncalibrated", probs_pre, "#d95f02"), (f"Temp Scaled (T={T_opt:.2f})", probs_post, "#1b9e77")]:
    cf, ac = np.max(pm, axis=1), (np.argmax(pm, axis=1) == y_gold_i).astype(float)
    ed = np.linspace(0, 1, 11)
    bx, by = [], []
    for b in range(10):
        m = (cf >= ed[b]) & (cf <= ed[b + 1]) if b == 0 else (cf > ed[b]) & (cf <= ed[b + 1])
        if np.any(m):
            bx.append(float(np.mean(cf[m])))
            by.append(float(np.mean(ac[m])))
    ax.plot(bx, by, "o-", color=cl, lw=2, label=nm)
ax.set(xlabel="Mean Predicted Confidence", ylabel="Empirical Accuracy", title="MP 10 Reliability Diagram (Gold Set)")
ax.legend()
ax.grid(alpha=0.3)
plt.tight_layout()
plt.savefig("reliability_diagram.png", dpi=200)
plt.close()

print("[4/5] Running B=10,000 paired bootstrap, McNemar & BH FDR (m=6)...")
p_base_i = np.argmax(m_base.predict_proba(X_gold), axis=1)
p_proto_i = np.argmax(m_proto.predict_proba(X_gold), axis=1)
p_rag3_i = np.argmax(m_rag3.logits_from_vecs(q_gold)[0], axis=1)
p_rag10_i = np.argmax(m_rag10.logits_from_vecs(q_gold)[0], axis=1)

specs = [
    ("RAG(k=5) vs MP7_Fixed_Base", preds5_i, p_base_i),
    ("RAG(k=3) vs MP7_Fixed_Base", p_rag3_i, p_base_i),
    ("RAG(k=10) vs MP7_Fixed_Base", p_rag10_i, p_base_i),
    ("Prototype vs MP7_Fixed_Base", p_proto_i, p_base_i),
    ("RAG(k=5) vs RAG(k=3)", preds5_i, p_rag3_i),
    ("RAG(k=5) vs RAG(k=10)", preds5_i, p_rag10_i),
]
fam, r_p = [], []
for nm, pa, pb in specs:
    pb_r = paired_bootstrap_f1(y_gold_i, pa, pb, n_cls, B=10000, seed=SEED)
    mc_r = exact_mcnemar(y_gold_i, pa, pb)
    r_p.append(pb_r["p_value"])
    fam.append({
        "comparison": nm,
        "delta_macro_f1": round(pb_r["delta_f1"], 4),
        "ci_95": [round(pb_r["ci_95"][0], 4), round(pb_r["ci_95"][1], 4)],
        "raw_p_value": round(pb_r["p_value"], 6),
        "mcnemar_p_value": round(mc_r["p_value"], 6),
        "mcnemar_table": mc_r["table"],
    })
bh_p, bh_s = benjamini_hochberg(r_p, alpha=0.05)
for row, ap, sg in zip(fam, bh_p, bh_s):
    row["bh_adj_p_value"] = round(ap, 6)
    row["reject_h0_fdr_005"] = bool(sg)

print("[5/5] Computing silver-pool CI-width vs n & cohort metrics...")
X_sil = [r["text"] for r in silver]
y_sil = [r["silver_label"] for r in silver]
y_sil_i = np.asarray([LABEL_TO_IDX[l] for l in y_sil], dtype=int)
q_sil = enc.encode(X_sil, batch_size=128, normalize_embeddings=True).astype(np.float32)
lg_sil, _, _ = m_rag5.logits_from_vecs(q_sil)
p_sil_i = np.argmax(lg_sil, axis=1)

ns = [25, 50, 100, 250, 500, 1000]
pwr = {}
for ns_i in ns:
    f1s = [
        quick_macro_f1(y_sil_i[ix], p_sil_i[ix], n_cls)
        for ix in (rng.choice(len(y_sil_i), size=ns_i, replace=True) for _ in range(500))
    ]
    w = float(np.percentile(f1s, 97.5) - np.percentile(f1s, 2.5))
    pwr[str(ns_i)] = {"ci_95_total_width": round(w, 4), "half_width": round(w / 2.0, 4)}

fig2, ax2 = plt.subplots(figsize=(6, 4.5))
ax2.plot(ns, [pwr[str(k)]["ci_95_total_width"] for k in ns], "s-", color="#2b5c8f", lw=2)
ax2.axvline(50, color="#d95f02", ls="--", label="MP 9/10 Gold Cap (n=50)")
ax2.set(xlabel="Subsample Size (n) on Silver Pool", ylabel="95% CI Total Width (Macro-F1)", title="Small-n Statistical Resolution")
ax2.legend()
ax2.grid(alpha=0.3)
plt.tight_layout()
plt.savefig("ci_width_vs_n.png", dpi=200)
plt.close()

cohorts = {}
for dec in ("1990s", "2000s", "2010s", "2020s"):
    sr = [r for r in silver if r["generation_cohort"] == dec]
    dm = compute_dev_metric(m_rag5, [r["text"] for r in sr], [r["silver_label"] for r in sr], LABELS)
    cohorts[dec] = {
        k: (round(dm[k], 4) if isinstance(dm[k], float) else dm[k])
        for k in ("n", "accuracy", "macro_f1", "ece_10", "grading_eligible")
    }

json.dump({
    "assignment": "MP 10",
    "graded_gold_rag5": graded_rag5,
    "graded_gold_mp7_base": graded_base,
    "graded_gold_prototype": graded_proto,
    "imbalance_counterexample": imbalance_counterexample(),
    "retrieval_metrics": ret_summary,
    "permutation_importance_30_repeats": perm_imp,
    "local_misclassified_explanations_count": len(mis_ex),
    "local_misclassified_explanations": mis_ex[:12],
    "calibration": {
        "optimal_temperature": round(T_opt, 4),
        "ece_10_pre": round(ece10_pre, 4),
        "ece_10_post": round(ece10_post, 4),
        "ece_15_pre": round(ece15_pre, 4),
        "ece_15_post": round(ece15_post, 4),
    },
    "hypothesis_family_bh_fdr": fam,
    "silver_power_curve_ci_width": pwr,
    "silver_cohort_stratified_advisory": cohorts,
}, open("results.json", "w"), indent=2)
print(f"[OK] MP 10 results.json saved | F1={graded_rag5['macro_f1']:.4f} | Misclassified={len(mis_ex)} | T_opt={T_opt:.3f}")
