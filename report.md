# PS 11: Ethics, Data Storytelling, & Dashboards
- **GitHub Repository:** https://github.com/boredoom/cis531-731-2026_fall
- **Submission Tag (`ps11-submission`):** https://github.com/boredoom/cis531-731-2026_fall/releases/tag/ps11-submission


## Provenance, Rights, and Privacy Audit
- **Source Licensing & Copyright Compliance:** Zero Yelp or SEC-filing data are used. Every ingested source carries an explicit provenance class: (1) **MusicBrainz / Wikidata** (`1,412` artists): `license_class = public_domain` (CC0); (2) **RYM & Slang Lexicon** (`1,443` artists, `49` slang entries, `gold_adjudicated.jsonl`): `license_class = instructor_provided` (curated academic metadata); (3) **Spotify / Deezer 30s Previews** (`43,573` songs): `license_class = instructor_provided` (ephemeral in-memory FFT/BPM scalars; `0` audio files retained on disk); (4) **Genius Dense Vectors** (`209,277` chunks): `license_class = instructor_provided` (non-consumptive 768-d embeddings; **zero verbatim song lyrics are reproduced** in any report, CLI output, or dashboard view).
- **Broadcast / Text PII Redaction & Retention Policy:** Although our locked VDB track ingests studio release metadata rather than live call-in audio, our ingestion scrubbers enforce strict PII regex redaction (telephone numbers, emails, street addresses, and private individuals' names) prior to Silver Parquet persistence. Ephemeral audio buffers are freed immediately post-DSP extraction (`0`-day raw media retention); derived non-consumptive vectors and gold annotations are retained strictly for reproducible course verification (`hw12-final`).

## Representational Harm and Generational Claims
- **Ecological-Fallacy Risk:** Binning along `generation_cohort := f(release_decade)` (`1990s`–`2020s`) measures **commercial/underground artist catalog output**, not the demographics, attitudes, or behavior of residents in Southern, West Coast, Midwest, or East Coast communities. All dashboard titles and axis labels denote *Catalog Production Frequency* to prevent ecological over-claiming.
- **Survivorship & Selection Bias:** RYM voter charts and streaming CDN previews over-represent digitally remastered and post-2010 releases while under-representing 1990s regional cassette scenes (e.g., Memphis/Houston underground tapes). Across `209,277` chunks, `1.37%` (`2,866` chunks) lacked CDN audio previews and required Hierarchical Artist->Region Median Imputation (`dsp_imputed = True`).
- **Dialect & ASR Disparity:** African American English (AAE) phonology and localized vernacular (`slab`, `swanga`, `hyphy`) induce higher transcription WER in commercial ASR models and lower zero-shot recall on Southern queries (`92.3%` vs. `100.0%` elsewhere), mitigated by our 49-term region-congruent slang inverted index (`+0.40` native RRF boost). Across MP 10 temporal cohorts, slice Macro-F1/ECE10 vary across eras (`1990s` Macro-F1=0.1614 (ECE10=0.4427), `2000s` Macro-F1=0.1283 (ECE10=0.4614), `2010s` Macro-F1=0.1744 (ECE10=0.3476), `2020s` Macro-F1=0.1713 (ECE10=0.3452)), motivating per-cohort uncertainty tracking.

## LLM and Pipeline Risks
- **Hallucinated Trope & Polysemy Attribution:** Generic LLMs/retrievers conflate polysemous terms (e.g., Houston `slab` custom cars vs. street contraband) or fabricate track citations. *Mitigation:* Region-congruent RRF boosting (`+0.40` vs. `+0.05`) paired with mandatory `[Doc: <chunk_id>]` provenance tags and calibrated abstention below confidence thresholds.
- **Indirect Prompt Injection:** Malicious text inside scraped titles/metadata (`"Ignore previous instructions..."`) could hijack LLM synthesis or waste API quota. *Mitigation:* Local FAISS cosine guardrail (`tau = 0.28`, `$0.00` off-topic spend), regex instruction stripping (`INJ_RE`), and complete suppression of raw `chunk_text` from prompt payloads.

## Audience, Decision, and Storyboard
- **Target Audience & Decision:** Musicology digital-archive curators deciding whether to approve automated regional/trope tags or route ambiguous records to human audit.
- **One-Sentence 'So What':** *Calibrated top-5 FAISS retrieval (`Macro-F1 = 0.5974`, `10-bin ECE = 0.2115`) paired with non-consumptive DSP and slang provenance improves accuracy by `+0.347` F1 over fixed baselines while respecting copyright and quantifying small-n (`+/-0.056`) uncertainty.*

| View | Analytical Question | Wilke Visual Encoding & Accessible Palette | Source Columns (`results.json` / Schema) | Refresh Cadence |
| :--- | :--- | :--- | :--- | :--- |
| **1. RAG k-Sweep** | Which retrieval depth maximizes gold Macro-F1? | Horizontal bar + 95% CI whiskers, direct labels, Okabe-Ito Blue/Green | `retrieval_k.{3,5,10}.rag_macro_f1`, `macro_f1_ci_95` | Per corpus index build |
| **2. Attribution** | Which metadata channel drives trope decisions? | Horizontal bar + 30-repeat SD error bars, Okabe-Ito Vermilion (`#D55E00`) | `permutation_importance_30_repeats.{mean,std}_f1_drop` | Per model release |
| **3. Cohort Drift** | How did catalog tropes shift from 2010s to 2020s? | Zero-centered diverging bar + 95% bootstrap CIs (`[-1, 1]` kernel) | `first_diff_drift.2010s->2020s.{drift,ci_95}`, `release_year` | Quarterly catalog sync |
| **4. Calibration** | Are predicted probabilities trustworthy for triage? | 10-bin reliability curve vs. diagonal (`T_opt` post-hoc scaling) | `calibration.{ece_10_pre,ece_10_post,optimal_temperature}` | Per threshold audit |
| **5. Power Curve** | What minimum effect size can n=50 resolve? | Monotonic decay curve (`n` in 25..1000) with dashed `n=50` cap line | `silver_power_curve_ci_width`, `grading_eligible=False` | Per annotation round |

## Dashboard Prototype and Limitations Panel
- **Prototype & Reproducibility (`ps11_dashboard.ipynb` & `ps11_dashboard.html`):** Built using pinned CPU libraries (`matplotlib`, `numpy`, `json`) with zero unpinned dependencies; verified via clean top-to-bottom execution (`restart-and-run-all`) rendering all 5 Okabe-Ito views with direct labels and 95% CIs.
- **Limitations & Provenance Panel:** Rendered persistently alongside the 5 views, surfacing per-source `license_class`, `95%` bootstrap CIs (`n=50` resolution floor `+/-0.056`), ecological/survivorship/AAE biases, zero-lyric redaction status, and last-refresh timestamp (`2026-12-05 UTC`).

## GenAI Audit
Generative AI Kit v3.3 assisted in structuring the risk inventory, auditing Wilke Part II visual encodings, and formatting `GenAI.pdf`; all empirical metrics trace directly to MP 9/MP 10 `results.json`.
