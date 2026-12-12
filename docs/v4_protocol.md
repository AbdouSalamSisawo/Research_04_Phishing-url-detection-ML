# Model v4: protocol fixed before training

Written before any v4 model was trained. It records what v4 changes, what it keeps, and the rule that decides whether it replaces v3.

## Motivation

Model v3 flags genuine sign-in pages of large services. In its training corpus, sign-in vocabulary is rare in legitimate URLs (0.8%) and common in phishing URLs (22.5%), so the model learned the words rather than the fraud.

## Change

Genuine sign-in and account URLs of established domains (Common Crawl, `CC-MAIN-2020-40`) are added to the legitimate class. See `scripts/collect_signin_urls.py`. Features, learners, search spaces, seeds and the model-selection rule are unchanged.

## Data roles

| Set | Role |
|---|---|
| Corpus development set + 80% of training-pool domains | Training, tuning and model selection |
| Corpus test set (identical to v3's) | Comparison with v3 |
| Remaining 20% of training-pool domains | Sign-in false-positive check |
| Sign-in pages of Majestic ranks 1-1,000, domains absent from the corpus | Main sign-in false-positive check; never trained on |
| OpenPhish and Majestic homepage snapshots | Out-of-source checks, as in v3 |

The corpus test set was already used once to report v3, and the weakness v4 addresses was found by examining v3. It is therefore a comparison set, not a fresh test. The evaluation pool is new.

## Deployment rule

v4 replaces v3 only if **all** of these hold, at the 0.5 threshold, against the same configuration trained without the added URLs:

1. The false-positive rate on the never-trained sign-in pages falls by at least 10 percentage points, with non-overlapping 95% Wilson intervals.
2. PR-AUC on the corpus test set falls by no more than 0.01.
3. Recall on the corpus test set falls by no more than 0.02.
4. Recall on the OpenPhish snapshot falls by no more than 0.03.

Recall on phishing URLs that contain sign-in vocabulary is reported whatever the outcome, because that is where the change is most likely to cost something. If any condition fails, v3 stays deployed and the result is reported as it is.

## Outcome (added after the experiment)

**Rejected; v3 stays deployed.** Condition 1 was met and conditions 2 to 4 were not. The rule above is unchanged from the version committed before training.

| Condition | Without augmentation | v4 | Change | Met |
|---|---|---|---|---|
| 1. Sign-in false-positive rate (350 URLs, never trained on) | 80.6% | 4.6% | -76.0 points | Yes |
| 2. Corpus test PR-AUC | 0.950 | 0.938 | -0.011 | No |
| 3. Corpus test recall | 86.0% | 82.1% | -3.8 points | No |
| 4. OpenPhish recall | 90.3% | 85.3% | -5.0 points | No |

Recall on phishing URLs with sign-in vocabulary fell from 95.3% to 87.0%. Full results: `notebooks/v4_signin_augmentation.ipynb` and `reports/v4/`.
