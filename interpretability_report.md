# MP 10: Data Science Interpretability & Metrics Scoring
- **GitHub Repository:** https://github.com/boredoom/cis531-731-2026_fall
- **Submission Tag (`mp10-submission`):** https://github.com/boredoom/cis531-731-2026_fall/releases/tag/mp10-submission
- **Inference Design ($H_0 / H_1$ & Assumptions):** $H_0: \mathbb{E}[\text{Macro-F1}(M_{\text{RAG},k=5})] = \mathbb{E}[\text{Macro-F1}(M_{\text{MP7-base}})]$ vs. $H_1: \mathbb{E}[\text{Macro-F1}(M_{\text{RAG},k=5})] > \mathbb{E}[\text{Macro-F1}(M_{\text{MP7-base}})]$. Paired bootstrap ($B=10,000$) handles non-linear Macro-F1 assuming i.i.d. gold items; exact binomial McNemar handles paired binary correctness when discordant counts $b+c < 25$; Benjamini-Hochberg controls FDR at $\alpha=0.05$ over pre-registered $m=6$ comparisons.


## Metric Derivations
- **Classification Averaging:** For class $c$ with $(TP_c, FP_c, FN_c)$ and support $s_c$, $P_c = TP_c/(TP_c+FP_c)$, $R_c = TP_c/(TP_c+FN_c)$, $F1_c = 2P_cR_c/(P_c+R_c)$. **Micro-F1** pools global counts (equals Accuracy `0.6000` in single-label multiclass); **Macro-F1** $= \frac{1}{C}\sum_c F1_c = 0.5974$; **Weighted-F1** $= \frac{1}{n}\sum_c s_c F1_c = 0.5956$. On `RAG(k=5)` class 0 (`Hustle_Narrative`), $TP_0=2, FP_0=3, FN_0=5 \Rightarrow F1_0=0.3333$.
- **Imbalance Counterexample ($n=20$, class supports $[16,2,2]$):** Majority-only **Model A** scores higher Accuracy (**0.800** vs. **0.650**) but lower Macro-F1 (**0.296** vs. **0.494**) than minority-aware **Model B**.
- **Retrieval & NIST OpenASR WER:** At $k=5$, `P@5`=0.3920, `Recall@5`=0.0441, `MRR@5`=0.6063, `nDCG@5`=0.4021. Under NIST OpenASR 2020 normalization, $\text{WER}=(S+D+I)/N_{\text{ref}}$; because insertions $I$ are unbounded, $\text{WER} > 100\%$ occurs whenever $S+D+I > N_{\text{ref}}$.

## Harness and Contracts
- **Interface (`harness/metrics.py`):** `evaluate(model, X, y, labels, grading_eligible)` enforces `@deal.pre` (aligned inputs, non-negative square CM) and `@deal.post` (metrics and 10/15-bin ECE bounded in $[0,1]$, $\sum CM_{ij} = n = 50$).
- **Source Separation & Unit Tests (`tests/test_harness.py`):** `compute_graded_metric` (`grading_eligible=True`) runs strictly on `gold_adjudicated.jsonl` ($n=50$), while `compute_dev_metric` (`grading_eligible=False`) isolates silver-pool runs ($N=1,200$). All 3 unit tests pass.

## Interpretability Analyses
**Global Permutation Importance (30 Repeats on Gold Set, Base Macro-F1 = `0.5974`):**
| Feature Channel | Mean Macro-F1 Drop (+/- SD) | Repeats |
| :--- | :---: | :---: |
| `Artist_Entity_Cue` | +0.1198 +/- 0.0575 | 30 |
| `RYM_Genre_Taxonomy` | +0.2667 +/- 0.0491 | 30 |
| `Trope_Descriptor_Text` | +0.3440 +/- 0.0501 | 30 |

**Local Retrieval Explanations (10 Misclassified Gold Examples, Top-3 of 5 Neighbors):**
| Gold ID | True Label | Predicted | Conf | Top Retrieved Neighbors (Cosine) |
| :--- | :--- | :--- | :---: | :--- |
| `gold_00` | `Hustle_Narrative` | `Chopper` | 1.000 | Hustle_Narrative(0.81), Chopper(0.81), Trap(0.80) |
| `gold_02` | `Lyrical_Sovereignty` | `Trap` | 1.000 | Trap(0.81), Trap(0.81), Boom_Bap(0.81) |
| `gold_03` | `Systemic_Critique` | `Regional_Authenticity` | 1.000 | Regional_Authenticity(0.82), Regional_Authenticity(0.82), Trap(0.82) |
| `gold_04` | `Boom_Bap` | `Chopper` | 0.581 | Chopper(0.85), Chopper(0.84), G_Funk(0.84) |
| `gold_07` | `Chopper` | `Trap` | 1.000 | Trap(0.78), Trap(0.78), Trap(0.77) |
| `gold_08` | `Hustle_Narrative` | `Trap` | 1.000 | Trap(0.85), Trap(0.80), Trap(0.79) |
| `gold_11` | `Systemic_Critique` | `Chopper` | 1.000 | Hustle_Narrative(0.68), Trap(0.67), Chopper(0.67) |
| `gold_15` | `Chopper` | `Hustle_Narrative` | 1.000 | Hustle_Narrative(0.81), Trap(0.79), Chopper(0.78) |
| `gold_16` | `Hustle_Narrative` | `Trap` | 1.000 | Trap(0.80), G_Funk(0.78), Hustle_Narrative(0.77) |
| `gold_17` | `Regional_Authenticity` | `G_Funk` | 1.000 | G_Funk(0.75), Hustle_Narrative(0.74), G_Funk(0.74) |

*Interpretation:* Shuffling `RYM_Genre_Taxonomy` triggers the largest F1 drop, confirming genre/subgenre descriptors anchor dense neighborhood structure, whereas misclassifications occur along sonic-vs-thematic boundaries (`Regional_Authenticity` vs. `G_Funk`/`Boom_Bap`) when top-$k$ cosines tie within $0.03$.

## Calibration and Statistical Comparison
- **Calibration (`reliability_diagram.png`):** Disjoint exemplar leave-one-out NLL scaling fits $T_{\text{opt}} = 8.406$. **10-bin ECE** improves from **0.4127** to **0.2115**, and **15-bin ECE** improves from **0.4127** to **0.2109**.
- **Pre-Registered Family ($m=6$), Paired Bootstrap ($B=10,000$), Exact McNemar & BH FDR ($\alpha=0.05$):**
| Comparison Hypothesis ($H_1$) | $\Delta$ Macro-F1 [95% CI] | Boot $p$ | McNemar $p$ | BH Adj $p$ | Reject $H_0$? |
| :--- | :---: | :---: | :---: | :---: | :---: |
| RAG(k=5) vs MP7_Fixed_Base | +0.2999 [0.157, 0.4144] | 0.0002 | 0.0018 | 0.0012 | `True` |
| RAG(k=3) vs MP7_Fixed_Base | +0.1264 [-0.0172, 0.2561] | 0.0906 | 0.3018 | 0.1087 | `False` |
| RAG(k=10) vs MP7_Fixed_Base | +0.1744 [0.0342, 0.2948] | 0.0120 | 0.0923 | 0.0180 | `True` |
| Prototype vs MP7_Fixed_Base | +0.0451 [-0.0473, 0.1317] | 0.3446 | 0.4531 | 0.3446 | `False` |
| RAG(k=5) vs RAG(k=3) | +0.1735 [0.0455, 0.3032] | 0.0044 | 0.0654 | 0.0132 | `True` |
| RAG(k=5) vs RAG(k=10) | +0.1254 [0.0244, 0.2326] | 0.0108 | 0.1250 | 0.0180 | `True` |

## Power, Stability, and Cohort Stratification
- **Silver-Pool CI Scaling (`ci_width_vs_n.png`, `grading_eligible=False`):** Half-widths shrink as $O(1/\sqrt{n})$ (n=25: +/-0.081 | n=50: +/-0.056 | n=100: +/-0.043 | n=250: +/-0.025 | n=500: +/-0.019 | n=1000: +/-0.013). At $n=50$ ($\pm 0.056$), small deltas ($|\Delta \text{F1}| < 0.06$, e.g. $k=5$ vs. $k=10$) **cannot** be resolved statistically.
- **Cohort-Stratified Advisory Metrics (`source=silver`, $N=1,200$):**
| Release Cohort | $n$ | Accuracy | Macro-F1 | 10-Bin ECE | `grading_eligible` |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `1990s` | 300 | 0.4433 | 0.1614 | 0.4427 | `False` |
| `2000s` | 300 | 0.4100 | 0.1283 | 0.4614 | `False` |
| `2010s` | 300 | 0.5367 | 0.1744 | 0.3476 | `False` |
| `2020s` | 300 | 0.5333 | 0.1713 | 0.3452 | `False` |

## GenAI Audit
Generative AI Kit v3.3 assisted with `deal` contract scaffolding, calibration/power plotting, and report formatting (`GenAI.pdf`). All graded numbers trace to `gold_adjudicated.jsonl` via `results.json`.
