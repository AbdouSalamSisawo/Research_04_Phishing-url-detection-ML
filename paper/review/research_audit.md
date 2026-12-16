# Research audit

Audit date: 2026-12-16. Nothing in the experiments, the manuscript or the application was changed. The checks in `verification/` can be rerun (commands at the end).

## Repository state

| | Research repository | ThreatLens AI application |
|---|---|---|
| Local path | `D:\Research_04_Phishing-url-detection-ML` | `D:\ThreatLens AI` |
| Branch and commit | `main`, `e4a2907` | `redesign/ui-ux`, `4688f2d` |
| Against GitHub | Identical, no uncommitted changes | Identical, no uncommitted changes |
| Tests | 44 passed, 3 skipped (sync tests, which pass when pointed at the application) | Not run |

The tests ran on scikit-learn 1.8.0, the version installed on this machine, not on the pinned 1.6.1. The rebuild of v3 used the pinned versions.

The live site is a JavaScript application, so a plain fetch shows only its title. Its displayed results were not checked in a browser.

## Findings that change the paper

### 1. The per-URL explanations are computed incorrectly (high)

**Status, 16 December 2026: fixed in both repositories, with a test against SHAP, and `fig15` regenerated. The fix is live: the deployed API returns the same contributions as SHAP for the landing page's example link.** The text below describes the code as it was audited.

**What is wrong.** `_boosting_expected_values` in `threatlens_features/explanation_service.py` must process children before parents. It sorts with `np.argsort(-nodes["depth"])`. `depth` is `uint32`, so negating it leaves 0 at 0 and turns every other depth into a very large number. The root is therefore processed first, using its children's stored Newton steps instead of their expected values. Every tree's root value is wrong, and so is the contribution of every tree's first split.

**Why nothing caught it.** The root value is added to the bias and subtracted from the first contribution, so the total is still exact. The 1e-6 check passes for any root value. The zero-mean unit test passes because its trees are too small to show the fault.

**Evidence** (500 test URLs):

| | v3 evaluation model | Deployed v5 |
|---|---|---|
| Mean log-odds on training data | 0.335 | 0.127 |
| Bias as implemented | 6.046 | 3.202 |
| Bias when corrected | 0.335 | -0.021 |
| Largest difference from SHAP's Saabas method, as implemented | 2.375 | 0.822 |
| Largest difference from SHAP's Saabas method, corrected | 0.0 | 0.0 |
| URLs whose top feature is unchanged by the correction | 2.4% | 59.2% |
| Average overlap of the top three features | 32% | 51% |

**What it affects.**

- Predictions, scores, verdicts and every performance metric: **not affected**.
- The local explanation figure (`fig15`), the zero-mean claim after Eq. 2, and the stated bias: wrong.
- The error analysis: the paper says the absence of suspicious words is the largest push towards benign for short look-alike domains (about -2.6). Corrected, that feature is not in the top four. The largest is the dot count (about -0.9).
- The application: the same line is on the local `main` and `origin/main` branches, so users are shown wrong contributions.

**Correction.** Sort on `-nodes["depth"].astype(np.int64)`. Then regenerate `fig15`, rewrite the affected text, and add a test that compares with SHAP on deep trees. The extractor and explanation files must stay identical in both repositories. The authors approved this and it was done (see the status line above).

### 2. The evidence for drift does not hold as written (high)

The manuscript compares 90% recall on a "2025 snapshot" with about 70% on late-2026 URLs and reads the gap as drift. Two problems:

- The snapshot is from **29 October 2026**, about one month before the newer set. `data/README.md` and the manuscript's own data section give that date too.
- The sets were filtered differently. The newer set excludes corpus domains and keeps at most three URLs per domain. The snapshot does neither, and 121 of its 300 URLs are on `pages.dev`.

| v3 recall | URLs | Recall |
|---|---|---|
| October 2026 snapshot, as reported | 300 | 90.7% |
| Same, corpus domains removed | 255 | 89.8% |
| Same, and at most 3 URLs per domain | 131 | 80.9% |
| 1 September - 26 November 2026 (v6's training phishing) | 2,500 | 62.8% |
| 27 November - 13 December 2026 | 927 | 69.6% |

The earlier months score lower than the later ones, so this is not a steady decline. The per-domain filter here keeps the first three URLs, where the study script samples three at random, so the 80.9% is approximate.

What the data supports: recall on recent phishing, sampled across domains, is about 63-70%, well below the 86% measured on the corpus. Age of the training data is a plausible cause, but these sets cannot separate it from sampling. The Wilson interval on the 300 URLs is also too narrow, because the URLs are not independent.

### 3. The explanation method is not new (high)

Lundberg, Erion and Lee (arXiv:1802.03888, 2018) describe the Saabas method as attributing changes in the model's expected output along the path, and state that it satisfies local accuracy. The SHAP library offers it for tree models as `approximate=True`. Corrected, this study's method matches that output exactly on scikit-learn's gradient boosting. TreeSHAP also sums to the model's output exactly (error 1.3e-14 on v3).

So exact additive explanations were already available for boosted trees. The paper cannot claim to remove a restriction, or that "explainability costs nothing" is a discovery. It can report a correct, checked implementation, and the finding in item 1 itself: **an additivity check cannot detect wrong attributions.**

## Other findings

| # | Finding | Severity | Evidence |
|---|---|---|---|
| 4 | "The test set is used once" is not true of the project. An earlier model was scored on it, and the v4, v5, schema 2.1.0 and v6 decisions all used it | High | Manuscript §8.1; protocols |
| 5 | "Significantly better than every other family" covers three tuned rivals. The neural network was second with default settings (0.931) and was never tuned or tested further | High | `t11`, `t15` |
| 6 | On the test set, boosting and random forest are tied. Paired domain bootstrap of the PR-AUC difference: -0.006 to +0.007. The p = 0.047 survives a Holm correction but not Bonferroni | Medium | `t15`, `t17`, `verification/` |
| 7 | At a 1% phishing rate, v3's test precision would be about 8.6%; at 10%, about 51% | High for practical claims | Computed from test recall and FPR |
| 8 | Data notes give domains queried, not domains kept. The 500 evaluation URLs come from 191 domains, not 511; the 2,500 training URLs from 875, not 1,719 | Medium | `data/README.md`; CSV and log files |
| 9 | The paper calls the scores well calibrated. The model metadata calls them "NOT a calibrated probability", and the model card says both. Calibration was measured on a balanced corpus only | Medium | `t20`; `model_metadata.json`; `MODEL_CARD.md` |
| 10 | The 0% flip rate follows from canonicalisation, so it is a design property, not a result. Also, `www.` and the bare domain can lead to different sites | Medium | Manuscript §6.3 |
| 11 | Links, badges and the Colab cell use the old repository name | Low | README, `CITATION.cff`, notebooks, declarations |
| 12 | v6's 5a condition failed by 0.001 PR-AUC, with no uncertainty estimate. The decision follows the rule, but the margin is within noise | Low | `t61` |

## Checked and found sound

- v3's test PR-AUC, recall and Brier score rebuild exactly from the cleaned corpus.
- Early stopping is off in every tuned run, so v3 and v5 are trained alike.
- The short suffix list causes no leakage: under the full Public Suffix List, no test URL shares a domain with training.
- The application's feature extractor is identical to the research copy.
- The corrected t-test is implemented as Nadeau and Bengio describe.
- Manuscript cross-references and citations resolve (static check passes).

## Supplied papers

All seven PDFs are in the authors' local folder. For this phase I read their abstracts and introductions, and for most of them the data, protocol or limitation passages. They have **not** yet been read in full; that is Phase 2.

## Rerunning the checks

Use an environment with `requirements.txt` plus `shap` and `tldextract`, from the repository root:

```
python paper/review/verification/check_v3_and_grouping.py .
python paper/review/verification/check_explanation_root_node.py . "D:/ThreatLens AI/backend/artifacts/phishing_model.joblib"
python paper/review/verification/check_openphish_sampling.py .
```

## Added later on 16 December 2026

- `t31` and `t32` in `reports/tables/` still list per-URL contributions computed before the fix. They were left as they are, because they are original results. `supplementary/results/s6_confident_errors_corrected.csv` has the corrected contributions for the same URLs. The new manuscript uses only the corrected values.
- `data/README.md` had wrong counts for two sets and was corrected to match the files: 2,500 URLs from 875 domains (1,719 with a query string), and 500 URLs from 191 domains (511 queried).
