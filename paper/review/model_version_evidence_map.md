# Model-version evidence map

Audit date: 2026-12-16, commit `e4a2907`. Every number below was read from the CSV or JSON named in the last column. v3's headline results (PR-AUC, recall and Brier score) were also rebuilt from the cleaned corpus in a clean environment with the pinned versions, and matched to six decimals (PR-AUC 0.945093, recall 0.860786, Brier 0.083931).

## Versions

All versions use 57 features, histogram gradient boosting and threshold 0.5. "Corpus test" is always the same 2,110 URLs from 1,288 domains.

| Version | Main change | Training data (evaluation model) | Evaluation data | Configuration | Key metrics | Decision | Evidence |
|---|---|---|---|---|---|---|---|
| **v3** (3.0.0) | Original study model, schema 2.0.0 | 9,093 corpus development URLs, 5,168 domains | Corpus test; OpenPhish snapshot (300); Majestic top 1,000 home pages | lr 0.0343, 200 iterations, 63 leaves, depth 10, min leaf 5, L2 0.843, early stopping off | PR-AUC 0.945 (0.924-0.962); ROC-AUC 0.950; accuracy 0.887; precision 0.882; recall 0.861; MCC 0.770; Brier 0.084; ECE 0.025 | **Selected in the study**; later replaced in the application by v5 | `notebooks/threatlens_phishing_url_detection.ipynb` §6-§19; `reports/tables/t13`-`t34`; `reports/results_summary.json` |
| **v4** | 772 sign-in URLs added at full weight; all families re-tuned | 9,702 URLs, of which 609 are sign-in URLs | Corpus test; 163 held-out sign-in URLs; 350 sign-in URLs from top-1,000 domains; OpenPhish (300) | Re-tuned: lr 0.0390, 800 iterations, 15 leaves | Sign-in FPR 80.6% to 4.6%; PR-AUC 0.950 to 0.938; recall 86.0% to 82.1%; OpenPhish 90.3% to 85.3% | **Rejected**: 3 of 4 conditions failed | `docs/v4_protocol.md`; `notebooks/v4_signin_augmentation.ipynb`; `reports/v4/tables/t36`, `t37` |
| **v5** (5.0.0) | 1,125 sign-in URLs at weight 0.15, chosen by cross-validation | 9,093 corpus + 1,125 sign-in = 10,218 | Corpus test; 397 new sign-in URLs (ranks above 10,000); OpenPhish (300); late-2026 OpenPhish (927) | v3's, unchanged | PR-AUC 0.939 (0.914-0.958); recall 0.845; sign-in FPR 83.6% to 19.4%; late-2026 recall 69.5% | **Accepted (5 of 5) and deployed** | `docs/v5_protocol.md`; `notebooks/v5_weighted_signin.ipynb`; `reports/v5/tables/t16`, `t36`, `t37`, `t41` |
| **Schema 2.1.0** | Click identifiers removed at inference; no retraining | v5's | v5's sets + 24-link probe | v5's | Probe 24 to 0 flagged; recall 0.8448 to 0.8438 (one URL) | **Rejected**: 1 of 6 checks failed | `docs/schema_2_1_protocol.md`; `reports/schema21/tables/t51`-`t54` |
| **v6 A+B** | Click-code copies of 15% of each class, plus 2,500 recent phishing and 2,448 recent legitimate URLs | v5's data + A + B | v5's sets; 487 legitimate URLs with query strings; probe; invariance pairs | v3's, unchanged | PR-AUC 0.928; recall 0.859; late-2026 recall 84.1%; query-string FPR 32.4% to 11.3%; sign-in FPR 19.4% to 28.7% | **Rejected**: 3 of 9 conditions failed | `docs/v6_plan.md`; `scripts/evaluate_v6.py`; `reports/v6/tables/t60`-`t64` |
| v6 A | Click-code copies only | v5's data + A | As above | v3's | PR-AUC 0.934; late-2026 recall 66.6%; probe 3 | **Rejected** (the one declared fallback): 3 conditions failed | `reports/v6/tables/t62`, `t63` |
| v6 B | Recent data only | v5's data + B | As above | v3's | PR-AUC 0.929; late-2026 recall 84.7%; Majestic FPR 6.4% | Never a candidate; attribution only | `reports/v6/tables/t63` |

## Which model is deployed

`ThreatLens AI/backend/artifacts/model_metadata.json` says `model_version` 5.0.0, refit on 12,328 records (11,203 corpus + 1,125 sign-in). The v5 metrics above come from the evaluation model trained on the development split. The refit model has no untouched test set, so its own performance is unmeasured.

## Rules to avoid mixing versions

1. Headline results (PR-AUC 0.945) belong to v3 only. They never describe the deployed model.
2. v4's "before" column (PR-AUC 0.950) is **not v3**. It is v4's re-tuned configuration trained without the added URLs. Do not place it next to v3's 0.945.
3. v5's "before" column is exactly v3.
4. Two Majestic figures exist: 1.4% of all 1,000 domains (v3, `t24`) and 0.8% of the 487 domains absent from later training data (`t65`). Always give the denominator.
5. Recall on "phishing with sign-in words" is not comparable across v5 and v6. v5 uses a longer word list (89.6%, n = 192) than `evaluate_v6.py` does (92.4%). Never compare the two.
6. The probe count for v5 is 23 of 24 for the evaluation model and 24 of 24 for the deployed refit.

## How far the decision rules can be dated

| Rule | Committed | Result committed | What can be claimed |
|---|---|---|---|
| v3 selection rule, criteria | 2026-11-18 01:23, `3e2c487` in the ThreatLens-AI repository | Trained 2026-11-22 03:11, committed 03:14 (`e8804c4`) | **Criteria fixed before the results** |
| v3 selection rule, eligibility of gradient boosting | Exact decomposition added 2026-11-22 01:32 (`4f7c2d4`); rule text changed in `e8804c4`, with the results | Same | **Not independent of earlier results.** The run of 18 November had already shown boosting in the lead (0.918 against 0.909) while it was not eligible |
| v4 | 2026-12-13 05:13 | 2026-12-13 06:59 | Fixed before the results |
| v5 | 2026-12-13 16:20 | 2026-12-13 18:17 | Fixed before the results |
| Schema 2.1.0 | 2026-12-15 21:23 | 2026-12-15 21:30 | Fixed before the results |
| v6 | 2026-12-15 23:11 | 2026-12-15 23:21 | Fixed before the results |

The v3 rows were corrected after the older notebook was found in the history of the application repository. Times are UTC+8.

None was lodged with an outside registry, so the paper should say "pre-specified", not "pre-registered". Commit times are set by the author's own machine.

## Unresolved

- **The "2025" OpenPhish snapshot is from 29 October 2026.** All 300 URLs match public-feed commit `cb437529` of that date; none match the four feeds checked from 29-30 October 2025. See `research_audit.md`, finding 2.
- **The author-side history of schema 1.1.0.** The manuscript says an earlier model was evaluated on the same test partition. No artefact of that run is in this repository.
