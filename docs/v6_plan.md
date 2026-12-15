# Model v6: plan (DRAFT, not yet fixed)

Drafted on 2026-12-15. **Status: draft for review.** Nothing below is binding until this line reads "Fixed on <date>" in a commit made before any v6 model is trained or any v6 evaluation data is scored. Any change to it after that point is a new protocol and must say so.

## Why v6

v5 (deployed as 5.0.0) has three known weaknesses. v6 targets the first two.

1. **Click-tracking codes.** A legitimate link copied from Google results or a social post is flagged because of the code the platform appends (`srsltid`, `gclid`, `fbclid`, ...). All 24 links in the tracking probe (8 legitimate pages × 3 codes) are flagged, scoring 57–97. The plain pages are not flagged. Cause: only 3.3% of the corpus's legitimate URLs have a query string at all, against 23.6% of phishing URLs, and 9 of the 10 corpus URLs with a click code are phishing. Removing the codes before scoring (schema 2.1.0) was tried and rejected, because it also lowered a real Facebook-spread phishing page from 77.5 to 9.8 (`docs/schema_2_1_protocol.md`). The app now shows a note on such links instead (ThreatLens AI commit `4688f2d`).
2. **Drift.** v5 catches 90.0% of the 2025 OpenPhish snapshot but only 69.5% of the fresh set from 27 November to 13 December 2026. The corpus dates from about 2020.
3. **Sign-in pages** of sites outside the app's established-site list: 19.4% are still flagged (v5 pool). This is not a v6 target. Condition 6 below only stops it getting worse.

## What changes

| | v6 |
|---|---|
| Features, extractor, schema | **Unchanged** (57 features, schema 2.0.0). No app change is needed to deploy v6 |
| Learner, hyperparameters, threshold | v3's, unchanged (as in v5). No re-tuning |
| Corpus split | Identical to v3 and v5 |
| v5's sign-in augmentation | Kept: 1,125 URLs at weight 0.15 |
| **A. Click-code augmentation** | New. See below |
| **B. Recent data, both classes** | New. See below |

### A. Click-code augmentation (counterfactual, both classes)

Teach the model that a click code carries no information. The method appends codes to URLs **of both classes at the same rate**, rather than adding codes to legitimate URLs only. Adding them to one class would teach the opposite mistake: phishing links do arrive through ads and social posts.

- For a fixed random 15% of training URLs in each class, add a copy with one click code appended. Codes are drawn uniformly from `srsltid`, `gclid`, `fbclid`, `msclkid` and `ttclid`. A code joins with `&` if a query already exists, `?` otherwise.
- The copy keeps the original's label, its domain group (so a URL and its copy never fall on both sides of a cross-validation split) and its weight.
- **Code values are synthetic**: random strings in each platform's published shape (character set, typical length, known prefix such as `IwAR` for fbclid). They are not real identifiers. This is disclosed in the report.
- Preferred alternative, if feasible: real legitimate URLs that carry click codes, from the Common Crawl columnar index (which can filter on query parameters, unlike the URL index used so far). It needs AWS Athena. If used, it replaces the legitimate half of the synthetic copies, and the phishing half stays synthetic.

### B. Recent data, both classes

Adding only new phishing would teach the model that "recent-looking" means phishing. So both classes get recent URLs, in matched numbers.

- **Phishing:** OpenPhish feed snapshots from its Git history, **1 September to 26 November 2026**. That is the window before v5's fresh set, which stays evaluation-only. Same cleaning as `scripts/fetch_openphish_history.py`: at most 3 URLs per registrable domain, none in the corpus or in any evaluation set.
- **Legitimate:** the same number of URLs from a 2026 Common Crawl crawl, on Majestic domains not in the corpus or any evaluation set. At most 3 URLs per domain, deep links included, so query strings occur naturally (target: similar to the new phishing's query-string share).
- Weight 1 for both. No weight search: one fixed recipe keeps the number of choices made after seeing data at zero.
- To check before collecting: OpenPhish's community terms are non-commercial. Training a research model on the feed must be allowed under them. If it is not, B uses PhishTank or another source whose terms allow training, and this plan is amended before it is fixed.

## Evaluation data (all collected after this plan is fixed, never trained on)

| Set | Role |
|---|---|
| **Fresh OpenPhish v6**: daily snapshots for 21 days starting the day after the plan is fixed, cleaned as above, also excluding all training windows | Main drift check |
| **Fresh legitimate v6**: 2026 Common Crawl URLs **with a query string**, on Majestic domains used nowhere else | Real (not synthetic) query-string false alarms |
| **Tracking probe**: the 24 URLs from `docs/schema_2_1_protocol.md`, kept as a permanent regression check for every future model | Click codes on known pages |
| **Click-code invariance pairs**: every URL in the two fresh v6 sets, and the v5 sign-in pool, scored with and without each of 3 click codes (synthetic values, different seed from training) | Does adding a code change the verdict, in either class? |
| Corpus test set, original OpenPhish (300), v5 fresh OpenPhish (927), v5 sign-in pool (397) | Comparison with v5 |

The 21-day collection window means the evaluation cannot run until about three weeks after the plan is fixed.

## Deployment rule

The comparison is with **deployed v5** (5.0.0, rebuilt exactly as `scripts/evaluate_schema21.py` does; the gate is reproducing t37). The candidate is **A + B together**. v6 replaces v5 only if **all** of these hold at threshold 0.5:

1. **Tracking probe:** at most 2 of the 24 URLs flagged (v5: 24).
2. **Invariance, legitimate:** adding a click code flips the verdict to phishing on at most 5% of legitimate URLs (fresh legitimate v6 and v5 sign-in pool, pooled).
3. **Invariance, phishing:** recall on fresh OpenPhish v6 *with* a click code appended is at most 0.02 below recall *without* one. Adding a code must not hide phishing, which is what sank schema 2.1.0.
4. **Drift:** recall on fresh OpenPhish v6 rises by at least 5 points, with non-overlapping 95% Wilson intervals.
5. **No regression on old data:** corpus test PR-AUC falls by at most 0.01. Corpus test recall falls by at most 0.02. Original OpenPhish recall falls by at most 0.03. These are v4's and v5's limits, unchanged.
6. **Sign-in pages:** FPR on the v5 sign-in pool rises by at most 3 points.
7. **Real query strings:** FPR on fresh legitimate v6 does not rise above v5's (point estimate).

**One fallback, declared now.** If A + B fails, **A alone** is assessed once under conditions 1–3 and 5–7. For A alone, condition 4 becomes "fresh OpenPhish v6 recall falls by at most 0.03". Nothing else is tried. If both fail, v5 stays deployed and the result is reported as it is. A and B are also each trained alone for attribution, and reported whatever the outcome. They are not candidates beyond the one fallback.

Also reported, without being conditions: Majestic top-1,000 home-page FPR, recall on phishing with sign-in vocabulary, calibration, and the fresh v5 set (927).

## If v6 is accepted

Refit on everything the candidate trained on, using the whole corpus, as for v3 and v5. Export as model version 6.0.0 with schema 2.0.0. Pass the backend validator. Then reassess the app's click-code note on the tracking probe and the invariance pairs: keep it, reword it, or retire it.
