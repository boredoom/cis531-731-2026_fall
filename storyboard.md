# PS 11 Five-View Wilke Dashboard Storyboard

| View | Analytical Question | Wilke Visual Encoding & Accessible Palette | Source Columns (`results.json` / Schema) | Refresh Cadence |
| :--- | :--- | :--- | :--- | :--- |
| **1. RAG k-Sweep** | Which retrieval depth maximizes gold Macro-F1? | Horizontal bar + 95% CI whiskers, direct labels, Okabe-Ito Blue/Green | `retrieval_k.{3,5,10}.rag_macro_f1`, `macro_f1_ci_95` | Per corpus index build |
| **2. Attribution** | Which metadata channel drives trope decisions? | Horizontal bar + 30-repeat SD error bars, Okabe-Ito Vermilion (`#D55E00`) | `permutation_importance_30_repeats.{mean,std}_f1_drop` | Per model release |
| **3. Cohort Drift** | How did catalog tropes shift from 2010s to 2020s? | Zero-centered diverging bar + 95% bootstrap CIs (`[-1, 1]` kernel) | `first_diff_drift.2010s->2020s.{drift,ci_95}`, `release_year` | Quarterly catalog sync |
| **4. Calibration** | Are predicted probabilities trustworthy for triage? | 10-bin reliability curve vs. diagonal (`T_opt` post-hoc scaling) | `calibration.{ece_10_pre,ece_10_post,optimal_temperature}` | Per threshold audit |
| **5. Power Curve** | What minimum effect size can n=50 resolve? | Monotonic decay curve (`n` in 25..1000) with dashed `n=50` cap line | `silver_power_curve_ci_width`, `grading_eligible=False` | Per annotation round |
