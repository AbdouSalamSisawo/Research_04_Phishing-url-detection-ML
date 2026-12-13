# Model v5: protocol fixed before training

Written on 2026-12-13, before any v5 model was trained or any v5 evaluation data was scored. It records what v5 changes, how its one free setting is chosen, and the rule that decides whether it replaces v3.

## Background

v4 added 772 genuine sign-in URLs to the legitimate class at full weight. It cut false alarms on genuine sign-in pages from 80.6% to 4.6%, but lost more phishing recall than its rule allowed, so it was rejected (`docs/v4_protocol.md`). An exploratory analysis made after that result suggested that a **smaller weight** on the added URLs keeps most of the benefit at a lower cost. v5 tests that idea on data that played no part in forming it.

## What changes, and what does not

| | v5 |
|---|---|
| Features, extractor, schema | Unchanged (57 features, schema 2.0.0) |
| Learner and hyperparameters | **v3's selected configuration, unchanged**: histogram gradient boosting with v3's tuned hyperparameters. No re-tuning |
| Threshold | 0.5, as in v3 |
| Corpus split | Identical to v3 (same rows, seed and grouping) |
| Added training data | All 1,125 cleaned sign-in URLs collected for v4 (`data/augmentation/legit_signin_urls.csv`, both pools; v4's evaluation pool is spent) |
| Free setting | The sample weight *w* given to the added URLs (corpus URLs keep weight 1) |

The reference model is the same configuration with *w* = 0, which is v3's own training recipe. Its corpus test results must reproduce v3's committed results; if they do not, the run stops.

## Choosing the weight (development data only)

- Grid: *w* ∈ {0, 0.05, 0.1, 0.15, 0.2, 0.25, 0.35, 0.5}.
- 3 × 5 repeated domain-grouped cross-validation on the development set (corpus development URLs plus the added URLs, grouped by registrable domain).
- For each *w*, the mean over the 15 folds of: corpus PR-AUC, corpus recall at 0.5, and the false-positive rate on the validation fold's added sign-in URLs.
- **Rule:** choose the largest *w* whose mean corpus recall is at most **1.0 point** below *w* = 0 and whose mean corpus PR-AUC is at most **0.005** below it. These margins are half the deployment limits below, because v4 lost more on the test set than in cross-validation.
- If no *w* > 0 qualifies, there is no v5 and v3 stays deployed.

Disclosure: the grid's range was informed by v4's exploratory weight comparison (`reports/v4/tables/t40_augmentation_weight_cv.csv`), which used development data only. No test or evaluation data below was used to choose it.

## Evaluation data

| Set | Status | Role |
|---|---|---|
| **v5 sign-in pool**: genuine sign-in and account URLs of Majestic-ranked domains **above rank 10,000** that no earlier collection queried (`data/augmentation/v5_eval_signin_urls.csv`, Common Crawl `CC-MAIN-2020-40`) | New | Main sign-in false-positive check. These sites are outside the application's established-site list, so this is where the model is the only protection |
| **Fresh OpenPhish set**: daily snapshots of the public feed, 2026-11-27 to 2026-12-13, minus the original snapshot and anything in the corpus, at most 3 URLs per registrable domain (927 URLs; `scripts/fetch_openphish_history.py`, commits in `data/augmentation/openphish_fresh_v5.commits.csv`) | New | Phishing recall on data never seen |
| Corpus test set (v3's) | Used for v3 and v4 | Comparison only |
| Original OpenPhish snapshot (300 URLs) | Used for v3 and v4 | Comparison only |
| Majestic top 1,000 home pages | Used for v3 and v4 | Reported, on domains absent from all training data |

## Deployment rule

v5 replaces v3 only if **all** of these hold at the 0.5 threshold, against the reference model (*w* = 0):

1. The false-positive rate on the v5 sign-in pool falls by at least 10 percentage points, with non-overlapping 95% Wilson intervals.
2. Corpus test PR-AUC falls by no more than 0.01.
3. Corpus test recall falls by no more than 0.02.
4. Recall on the original OpenPhish snapshot falls by no more than 0.03.
5. Recall on the fresh OpenPhish set falls by no more than 0.03.

Conditions 2 to 4 are v4's, unchanged. Condition 5 is added. Recall on phishing URLs with sign-in vocabulary is reported whatever the outcome. If any condition fails, v3 stays deployed and the result is reported as it is.

## If v5 is accepted

The model is refit with the chosen *w* on the whole corpus plus the 1,125 added URLs, as v3 was refit on the whole corpus, and exported as model version 5.0.0 with the same schema. The v5 sign-in pool is never trained on, so it stays a clean record of this evaluation. The backend's validator must pass before the artefacts are committed to the application.

## Outcome (added after the run, 2026-12-13)

The weight rule chose ***w* = 0.15** on development data (`reports/v5/tables/t41_weight_selection.csv`). The reference model reproduced v3's committed test metrics exactly. **All five conditions were met, so v5 replaces v3** (`reports/v5/tables/t37_v5_deployment_rule.csv`):

| Condition | Reference (v3) | v5 | Change | Limit |
|---|---|---|---|---|
| 1. Sign-in FPR, v5 pool (397 URLs) | 83.6% [79.7, 86.9] | 19.4% [15.8, 23.6] | −64.2 points | ≤ −10, disjoint CIs |
| 2. Corpus test PR-AUC | 0.9451 | 0.9388 | −0.0063 | ≥ −0.01 |
| 3. Corpus test recall | 0.8608 | 0.8448 | −0.0159 | ≥ −0.02 |
| 4. OpenPhish recall, original (300) | 0.9067 | 0.9000 | −0.0067 | ≥ −0.03 |
| 5. OpenPhish recall, fresh (927) | 0.6958 | 0.6947 | −0.0011 | ≥ −0.03 |

Recall on corpus phishing URLs with sign-in vocabulary fell from 95.8% to 89.6% (n = 192); recall without it was nearly unchanged (83.6% to 83.2%). The test-set losses were about twice the cross-validation losses, as with v4, which is why the selection margins were set at half the limits. Both models catch only about 70% of the fresh OpenPhish URLs, against about 90% of the 2025 snapshot; that drift is separate from v5. The refit model was exported as 5.0.0 and passed the backend's validator.
