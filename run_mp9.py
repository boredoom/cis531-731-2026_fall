import json
import numpy as np
import faiss
import torch
import torch.nn as nn
from sklearn.metrics import (
    cohen_kappa_score,
    confusion_matrix,
    f1_score,
    accuracy_score,
)
from sentence_transformers import SentenceTransformer
from classifiers import (
    EmbeddingPrototypeClassifier,
    FixedDemonstrationLLMClassifier,
    LABELS,
    LABEL_TO_IDX,
    IDX_TO_LABEL,
)

SEED = 42
rng = np.random.RandomState(SEED)
torch.manual_seed(SEED)


def boot_ci(vals, n_boot=1000, seed=42):
    r = np.random.RandomState(seed)
    arr = np.asarray(vals, dtype=float)
    n = len(arr)
    means = [np.mean(arr[r.choice(n, n, replace=True)]) for _ in range(n_boot)]
    return float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def boot_metric_ci(y_true, y_pred, metric_fn, n_boot=1000, seed=42):
    r = np.random.RandomState(seed)
    yt = np.asarray(y_true)
    yp = np.asarray(y_pred)
    n = len(yt)
    scores = []
    for _ in range(n_boot):
        idx = r.choice(n, n, replace=True)
        scores.append(metric_fn(yt[idx], yp[idx]))
    return float(np.percentile(scores, 2.5)), float(np.percentile(scores, 97.5))


def macro_f1_fn(a, b):
    return f1_score(a, b, labels=LABELS, average="macro", zero_division=0)


print("[1/5] Loading gold, partner, exemplar, and silver datasets...")
gold_adj = [json.loads(x) for x in open("gold_adjudicated.jsonl")]
partner = [json.loads(x) for x in open("gold_partner.jsonl")]
overlap_ids = [x.strip() for x in open("overlap_ids.txt") if x.strip()]
exemplars = [json.loads(x) for x in open("mp9_exemplar_pool.jsonl")]
silver_pool = [json.loads(x) for x in open("silver_pool.jsonl")]

gold_map = {r["id"]: r for r in gold_adj}
part_map = {r["id"]: r for r in partner}

y_a1 = [gold_map[oid]["label"] for oid in overlap_ids]
y_a2 = [part_map[oid]["label"] for oid in overlap_ids]

pct_agree = float(np.mean([a == b for a, b in zip(y_a1, y_a2)]))
kappa = float(cohen_kappa_score(y_a1, y_a2, labels=LABELS))
k_lo, k_hi = boot_metric_ci(
    y_a1, y_a2, lambda a, b: cohen_kappa_score(a, b, labels=LABELS)
)
cm = confusion_matrix(y_a1, y_a2, labels=LABELS).tolist()

iaa_results = {
    "overlap_count": len(overlap_ids),
    "percent_agreement": pct_agree,
    "cohens_kappa": kappa,
    "kappa_ci_95": [k_lo, k_hi],
    "labels": LABELS,
    "confusion_matrix": cm,
    "disagreements": [
        {
            "id": oid,
            "arron": gold_map[oid]["label"],
            "zack": part_map[oid]["label"],
        }
        for oid in overlap_ids
        if gold_map[oid]["label"] != part_map[oid]["label"]
    ],
}
print(
    f"  IAA (n={len(overlap_ids)}): Agree={pct_agree:.2%}, "
    f"Kappa={kappa:.4f} [{k_lo:.4f}, {k_hi:.4f}]"
)

print("[2/5] Running weak-supervision LFs + MP 7 classifier...")
encoder = SentenceTransformer("all-mpnet-base-v2")
mp7_proto = EmbeddingPrototypeClassifier(encoder, temperature=0.1)
mp7_proto.fit(exemplars)


def lf_dsp_acoustic(rec):
    bpm = rec.get("bpm_canonical", 100.0)
    bass = rec.get("sub_bass_ratio", 0.25)
    reg = str(rec.get("macro_region", "")).lower()
    txt = rec.get("text", "").lower()
    if bpm >= 128.0 or "chopper" in txt or "double-time" in txt:
        return "Chopper"
    if (bass >= 0.36 and "south" in reg) or "trap" in txt or "808" in txt:
        return "Trap"
    if (80.0 <= bpm <= 96.0 and "west" in reg) or "g-funk" in txt:
        return "G_Funk"
    if (85.0 <= bpm <= 102.0 and "east" in reg) or "boom bap" in txt:
        return "Boom_Bap"
    return None


def lf_regional_origin(rec):
    reg = str(rec.get("macro_region", "")).lower()
    txt = rec.get("text", "").lower()
    cities = ["atlanta", "brooklyn", "compton", "detroit", "houston", "chicago"]
    if any(w in txt for w in cities) or "regional" in txt:
        return "Regional_Authenticity"
    if "west" in reg:
        return "G_Funk"
    if "east" in reg:
        return "Boom_Bap"
    if "south" in reg:
        return "Trap"
    return None


def lf_lexicon_keywords(rec):
    txt = rec.get("text", "").lower()
    hustle_kw = ["hustle", "money", "grind", "gangsta", "street", "hardcore"]
    crit_kw = ["police", "system", "conscious", "political", "protest"]
    lyrical_kw = ["rhyme", "lyrical", "flow", "freestyle", "battle", "abstract"]
    if any(w in txt for w in hustle_kw):
        return "Hustle_Narrative"
    if any(w in txt for w in crit_kw):
        return "Systemic_Critique"
    if any(w in txt for w in lyrical_kw):
        return "Lyrical_Sovereignty"
    return None


LF_WEIGHTS = {"mp7": 0.45, "dsp": 0.25, "region": 0.15, "lexicon": 0.15}
LF_LIST = [
    ("dsp", lf_dsp_acoustic),
    ("region", lf_regional_origin),
    ("lexicon", lf_lexicon_keywords),
]


def weighted_vote(texts, records=None):
    mp7_preds = mp7_proto.predict(texts)
    out_labels = []
    out_confs = []
    for i, txt in enumerate(texts):
        rec = records[i] if records else {"text": txt}
        scores = {lbl: 0.0 for lbl in LABELS}
        scores[mp7_preds[i]] += LF_WEIGHTS["mp7"]
        for key, fn in LF_LIST:
            vote = fn(rec)
            if vote in scores:
                scores[vote] += LF_WEIGHTS[key]
        best_lbl = max(LABELS, key=lambda l: scores[l])
        total_w = sum(scores.values())
        out_labels.append(best_lbl)
        out_confs.append(float(scores[best_lbl] / max(total_w, 1e-9)))
    return out_labels, out_confs


silver_texts = [r["text"] for r in silver_pool]
silver_labels, silver_confs = weighted_vote(silver_texts, silver_pool)

with open("silver_labeled.jsonl", "w") as out_f:
    for r, lbl, conf in zip(silver_pool, silver_labels, silver_confs):
        row = dict(r)
        row["silver_label"] = lbl
        row["silver_confidence"] = round(conf, 4)
        row["source"] = "silver"
        out_f.write(json.dumps(row) + "\n")

gold_texts = [r["text"] for r in gold_adj]
gold_true = [r["label"] for r in gold_adj]
gold_silver_pred, _ = weighted_vote(gold_texts, gold_adj)

sg_acc = float(accuracy_score(gold_true, gold_silver_pred))
sg_f1 = float(macro_f1_fn(gold_true, gold_silver_pred))
sg_kappa = float(cohen_kappa_score(gold_true, gold_silver_pred, labels=LABELS))
sg_f1_lo, sg_f1_hi = boot_metric_ci(gold_true, gold_silver_pred, macro_f1_fn)
sg_acc_lo, sg_acc_hi = boot_metric_ci(
    gold_true, gold_silver_pred, accuracy_score
)

silver_dist = {lbl: int(silver_labels.count(lbl)) for lbl in LABELS}
ws_results = {
    "silver_pool_size": len(silver_pool),
    "weights": LF_WEIGHTS,
    "silver_class_distribution": silver_dist,
    "silver_vs_gold_accuracy": sg_acc,
    "silver_vs_gold_accuracy_ci_95": [sg_acc_lo, sg_acc_hi],
    "silver_vs_gold_macro_f1": sg_f1,
    "silver_vs_gold_macro_f1_ci_95": [sg_f1_lo, sg_f1_hi],
    "silver_vs_gold_kappa": sg_kappa,
}
print(
    f"  Silver-vs-Gold (n=50): Acc={sg_acc:.4f}, "
    f"F1={sg_f1:.4f} [{sg_f1_lo:.4f}, {sg_f1_hi:.4f}], Kappa={sg_kappa:.4f}"
)

print("[3/5] Evaluating FAISS top-k retrieval (k in {3, 5, 10})...")
ex_texts = [r["text"] for r in exemplars]
ex_labels = [r["label"] for r in exemplars]
ex_embs = encoder.encode(ex_texts, normalize_embeddings=True).astype(np.float32)
gold_embs = encoder.encode(gold_texts, normalize_embeddings=True).astype(
    np.float32
)

faiss_index = faiss.IndexFlatIP(ex_embs.shape[1])
faiss_index.add(ex_embs)

fixed_demos = []
for lbl in LABELS:
    for r in exemplars:
        if r["label"] == lbl:
            fixed_demos.append(r)
            break

mp7_baseline = FixedDemonstrationLLMClassifier(encoder, seed=SEED)
mp7_baseline.fit(fixed_demos)
base_preds = mp7_baseline.predict(gold_texts)
base_f1 = float(macro_f1_fn(gold_true, base_preds))
base_lo, base_hi = boot_metric_ci(gold_true, base_preds, macro_f1_fn)

rag_results = {
    "mp7_fixed_baseline": {
        "macro_f1": base_f1,
        "macro_f1_ci_95": [base_lo, base_hi],
    },
    "retrieval_k": {},
}

for k in [3, 5, 10]:
    sims, idxs = faiss_index.search(gold_embs, k)
    p_at_k_list = []
    r_at_k_list = []
    rag_preds = []
    for i, true_lbl in enumerate(gold_true):
        ret_lbls = [ex_labels[j] for j in idxs[i]]
        rel_hits = sum(1 for l in ret_lbls if l == true_lbl)
        total_rel_in_pool = sum(1 for l in ex_labels if l == true_lbl)
        p_at_k_list.append(rel_hits / float(k))
        r_at_k_list.append(rel_hits / float(max(total_rel_in_pool, 1)))

        class_scores = np.zeros(len(LABELS), dtype=np.float64)
        for rank_idx, ex_idx in enumerate(idxs[i]):
            w = max(float(sims[i][rank_idx]), 1e-4)
            class_scores[LABEL_TO_IDX[ex_labels[ex_idx]]] += w
        rag_preds.append(IDX_TO_LABEL[int(np.argmax(class_scores))])

    p_mean = float(np.mean(p_at_k_list))
    p_lo, p_hi = boot_ci(p_at_k_list)
    r_mean = float(np.mean(r_at_k_list))
    r_lo, r_hi = boot_ci(r_at_k_list)
    rag_f1 = float(macro_f1_fn(gold_true, rag_preds))
    f1_lo, f1_hi = boot_metric_ci(gold_true, rag_preds, macro_f1_fn)
    rag_results["retrieval_k"][str(k)] = {
        "p_at_k": p_mean,
        "p_at_k_ci_95": [p_lo, p_hi],
        "recall_at_k": r_mean,
        "recall_at_k_ci_95": [r_lo, r_hi],
        "rag_macro_f1": rag_f1,
        "rag_macro_f1_ci_95": [f1_lo, f1_hi],
        "delta_vs_mp7_baseline": round(rag_f1 - base_f1, 4),
    }
    print(
        f"  RAG k={k:<2}: P@{k}={p_mean:.4f} [{p_lo:.3f},{p_hi:.3f}] | "
        f"R@{k}={r_mean:.4f} | F1={rag_f1:.4f} [{f1_lo:.3f},{f1_hi:.3f}]"
    )

print("[4/5] Running decade cohort convolution & PyTorch 1D kernel...")
COHORTS = ["1990s", "2000s", "2010s", "2020s"]
cohort_items = {c: [] for c in COHORTS}
for r, lbl in zip(silver_pool, silver_labels):
    c = r["generation_cohort"]
    if c in cohort_items:
        cohort_items[c].append(LABEL_TO_IDX[lbl])

M = np.zeros((len(COHORTS), len(LABELS)), dtype=np.float32)
for ci_idx, c in enumerate(COHORTS):
    arr = np.asarray(cohort_items[c], dtype=np.int64)
    if len(arr) > 0:
        counts = np.bincount(arr, minlength=len(LABELS))
        M[ci_idx] = counts / np.sum(counts)

M_pad = np.pad(M, ((1, 1), (0, 0)), mode="edge")
M_smooth = 0.25 * M_pad[:-2] + 0.50 * M_pad[1:-1] + 0.25 * M_pad[2:]
M_diff = M[1:] - M[:-1]

boot_diffs = []
for _ in range(1000):
    M_b = np.zeros_like(M)
    for ci_idx, c in enumerate(COHORTS):
        arr = np.asarray(cohort_items[c], dtype=np.int64)
        if len(arr) > 0:
            samp = arr[rng.choice(len(arr), len(arr), replace=True)]
            counts = np.bincount(samp, minlength=len(LABELS))
            M_b[ci_idx] = counts / np.sum(counts)
    boot_diffs.append(M_b[1:] - M_b[:-1])
boot_diffs = np.asarray(boot_diffs)
diff_ci_lo = np.percentile(boot_diffs, 2.5, axis=0)
diff_ci_hi = np.percentile(boot_diffs, 97.5, axis=0)

x_seq = torch.tensor(M.T, dtype=torch.float32).unsqueeze(1)


class DecadeConvForecaster(nn.Module):
    def __init__(self):
        super().__init__()
        self.conv = nn.Conv1d(1, 1, kernel_size=2, padding=0, bias=True)

    def forward(self, x):
        return self.conv(x)


torch.manual_seed(SEED)
conv_net = DecadeConvForecaster()
opt = torch.optim.Adam(conv_net.parameters(), lr=0.02)
loss_fn = nn.MSELoss()

for _ in range(400):
    opt.zero_grad()
    pred_steps = conv_net(x_seq[:, :, :3])
    loss = loss_fn(pred_steps, x_seq[:, :, 1:3])
    loss.backward()
    opt.step()

with torch.no_grad():
    all_preds = conv_net(x_seq).squeeze(1).numpy()
    learned_2020s = all_preds[:, 2]
    actual_2020s = M[3]
    persist_2020s = M[2]
    lin_diff_2020s = M[2] + M_diff[1]
    smooth_2020s = M_smooth[2]

    mse_learned = float(np.mean((learned_2020s - actual_2020s) ** 2))
    mse_persist = float(np.mean((persist_2020s - actual_2020s) ** 2))
    mse_smooth = float(np.mean((smooth_2020s - actual_2020s) ** 2))
    mse_lindiff = float(np.mean((lin_diff_2020s - actual_2020s) ** 2))

learned_weights = conv_net.conv.weight.detach().squeeze().tolist()
learned_bias = float(conv_net.conv.bias.detach().item())

raw_freq_dict = {
    c: [round(float(v), 4) for v in M[i]] for i, c in enumerate(COHORTS)
}
smooth_freq_dict = {
    c: [round(float(v), 4) for v in M_smooth[i]]
    for i, c in enumerate(COHORTS)
}
drift_dict = {}
for i in range(len(COHORTS) - 1):
    step_key = f"{COHORTS[i]}->{COHORTS[i+1]}"
    drift_dict[step_key] = {}
    for j in range(len(LABELS)):
        drift_dict[step_key][LABELS[j]] = {
            "drift": round(float(M_diff[i, j]), 4),
            "ci_95": [
                round(float(diff_ci_lo[i, j]), 4),
                round(float(diff_ci_hi[i, j]), 4),
            ],
        }

conv_results = {
    "cohorts": COHORTS,
    "cohort_counts": {c: len(cohort_items[c]) for c in COHORTS},
    "raw_trope_frequencies": raw_freq_dict,
    "smoothed_frequencies": smooth_freq_dict,
    "first_diff_drift": drift_dict,
    "pytorch_1d_conv": {
        "learned_weights": [round(float(w), 4) for w in learned_weights],
        "learned_bias": round(learned_bias, 4),
        "heldout_2020s_forecast_mse": {
            "learned_conv1d": round(mse_learned, 6),
            "fixed_smoothing_025_05_025": round(mse_smooth, 6),
            "fixed_persistence": round(mse_persist, 6),
            "fixed_first_diff_extrap": round(mse_lindiff, 6),
        },
    },
}
print(
    f"  Held-out 2020s MSE: Learned={mse_learned:.6f} vs "
    f"Smooth={mse_smooth:.6f}, Diff={mse_lindiff:.6f}"
)

results = {
    "assignment": "MP 9",
    "track": "VDB Track (CIS 731 Custom PS 6 Ontology)",
    "seed": SEED,
    "labels": LABELS,
    "inter_annotator_agreement": iaa_results,
    "weak_supervision": ws_results,
    "retrieval_augmented_classification": rag_results,
    "cohort_convolution": conv_results,
}

with open("results.json", "w") as f:
    json.dump(results, f, indent=2)
print("[5/5] Saved consolidated results.json")
