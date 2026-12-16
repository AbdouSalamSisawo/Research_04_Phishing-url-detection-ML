# Supplementary evaluation protocol

Written on 2026-12-16, before any of the experiments below were run. These analyses were added while the manuscript was being revised, after the v3 test results were known. They are additional evaluations and do not select, replace or retrain any reported model. No original table, figure, model or protocol is changed. Every output goes to `supplementary/results/`.

Models evaluated:

- **v3**: the study model, rebuilt with the published split (seed 42) and published hyperparameters. The rebuild must reproduce test PR-AUC 0.945093.
- **v5**: the deployed artefact (`backend/app/ml`), reported separately. It was trained on the whole labelled corpus plus sign-in URLs, so it is never scored on corpus data here.

Decision threshold 0.5 throughout. Seed 42.

## S1. Recall on recent phishing under one sampling rule

The earlier recall figures for different periods were computed on samples built in different ways. Here every period gets the same treatment: canonical de-duplication, removal of every registrable domain in the labelled corpus, then a random cap of three URLs per registrable domain (200 random draws, mean reported). 95% intervals come from 2,000 bootstrap resamples of domains. Uncapped recall and the mean of per-domain recall are reported next to it. Periods: snapshot of 29 October 2026; 1 September to 26 November 2026; 27 November to 13 December 2026.

## S2. External labelled datasets

| Dataset | Part used | Licence | Reason |
|---|---|---|---|
| PhreshPhish (revision `eca603e0`) | official test split, `url`, `label` and `date` columns only | CC BY 4.0 | recent, built independently, designed to limit leakage |
| PhiUSIIL (UCI 967) | `URL` and `label` columns | CC BY 4.0 | widely used; its legitimate URLs are reported to share one format |

Cleaning is the same as for the corpus (length at most 2,048, parsable, conflicting labels dropped, canonical de-duplication). Registrable domains present in the labelled corpus are removed, and then at most three random URLs per domain and class are kept. No threshold is tuned on these data.

Reported: URLs and domains per class, ROC-AUC, recall, false-positive rate, PR-AUC after reweighting the classes to 50% phishing, all with domain-cluster bootstrap intervals (1,000). Also, for each dataset: (a) PR-AUC of a model of the same type and hyperparameters trained inside that dataset (domain-grouped 5-fold, at most 20,000 URLs), and (b) the format shares (bare home page, `www.`, HTTPS, query string) per class with the best single-feature ROC-AUC. (a) minus the transferred result is the drop from within-dataset to cross-dataset evaluation.

The direction of the result is not assumed. A poor result is reported like a good one.

## S3. Additional baselines

Same development set, same five grouped folds for tuning, same fifteen repeated grouped folds for comparison, same single test set as the original study:

- **Tuned multilayer perceptron** on the 57 features (40 random configurations).
- **Character n-gram logistic regression** (TF-IDF of character n-grams in the canonical URL; 12 configurations).
- **Character-level convolutional network**, the character branch described for URLNet (embedding size 32, filter widths 3 to 6, global max pooling, one hidden layer), reimplemented in PyTorch. First 200 characters. Learning rate (2 values) and epochs (1 to 15) tuned on the folds. It is a reimplementation and not the authors' code or weights.

Each is compared with v3's histogram gradient boosting by the corrected resampled t-test (three tests, Holm adjustment). Test-set results are reported for context. The test set has already been used in the study, so these are not fresh hold-out results.

## S4. Domain leakage with uncertainty

Ten repeats of 5-fold cross-validation over the full corpus with random splitting and with domain-grouped splitting, for histogram gradient boosting and for the character n-gram model (the configuration selected in S3). Reported: PR-AUC and accuracy under each protocol, and their difference with its spread over repeats. Under random splitting, accuracy is also split by whether the validation URL's domain occurs in the training folds.

## S5. Precision at realistic phishing rates

From v3's test recall and false-positive rate, precision at 50%, 10%, 1% and 0.1% phishing, with domain-cluster bootstrap intervals.

## S6. Path attribution against TreeSHAP

For v3 on the whole test set, with the corrected code: equality with SHAP's path-dependent approximation, local accuracy, and agreement with TreeSHAP (top-1, top-3, sign, rank correlation).

## S7. Do the character models keep their advantage elsewhere? (added later)

Added on 2026-12-16 **after** the S3 tuning scores were seen (character n-gram model 0.957 against 0.940 for v3's configuration) and before S7 itself or the S2 results were run or read. It is exploratory. No model is tuned or selected on it.

v3, the selected character n-gram model and the selected character network, all trained on the development set, are scored at threshold 0.5 on: the corpus test set; both external datasets (the S2 samples); the recent OpenPhish sets (corpus domains removed, at most three URLs per domain); the 397 sign-in URLs; the 487 legitimate URLs with query strings; and the Majestic top-1,000 home pages absent from the corpus. Differences from v3 are paired, with domain-cluster bootstrap intervals (1,000). No correction for multiple comparisons is made, so single intervals should not be read as tests.

## S8. Does a missing query string in the training data cause false alarms? (added later)

Added on 2026-12-16 **after** the S2 format shares showed that legitimate URLs almost never carry a query string in any of the three datasets (3.4%, 0.06% and 0.0% of raw URLs), and before S8 was run. Exploratory.

v3's configuration is trained on (a) the corpus development set, (b) the 20,000-URL PhreshPhish sample of S2 and (c) the 20,000-URL PhiUSIIL sample of S2. Each model scores the same legitimate pages at threshold 0.5: the 487 URLs with query strings, **the same URLs with the query string removed**, the 397 sign-in URLs, and the Majestic top-1,000 home pages absent from the corpus. The paired difference between the first two sets is the effect of the query string alone. Evaluation domains that occur in a model's training sample are excluded for that model. Intervals: domain-cluster bootstrap, 2,000 replicates.
