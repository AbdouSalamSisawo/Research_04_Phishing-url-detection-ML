# Model v6: protocol fixed before training

**Status: Fixed on 2026-12-15**, before any v6 data was collected, any v6 model was trained or any v6 evaluation was scored. The draft of the same day (commit `d3bff52`) is superseded. Its one substantive change is the drift test set (see "Change from the draft"). Any change after this commit is a new protocol and must say so.

## Why v6

v5 (deployed as 5.0.0) has three known weaknesses. v6 targets the first two.

1. **Click-tracking codes.** A legitimate link copied from Google results or a social post is flagged because of the code the platform appends (`srsltid`, `gclid`, `fbclid`, ...). All 24 links in the tracking probe (8 legitimate pages × 3 codes) are flagged, scoring 57–97. The plain pages are not flagged. Cause: only 3.3% of the corpus's legitimate URLs have a query string at all, against 23.6% of phishing URLs, and 9 of the 10 corpus URLs with a click code are phishing. Removing the codes before scoring (schema 2.1.0) was tried and rejected, because it also lowered a real Facebook-spread phishing page from 77.5 to 9.8 (`docs/schema_2_1_protocol.md`). The app now shows a note on such links instead (ThreatLens AI commit `4688f2d`).
2. **Drift.** v5 catches 90.0% of the 2025 OpenPhish snapshot but only 69.5% of the fresh set from 27 November to 13 December 2026. The corpus dates from about 2020.
3. **Sign-in pages** of sites outside the app's established-site list: 19.4% are still flagged (v5 pool). This is not a v6 target. Condition 6 below only stops it getting worse.

## What changes

| Item | v6 |
|---|---|
| Features, extractor, schema | **Unchanged** (57 features, schema 2.0.0). No app change is needed to deploy v6 |
| Learner, hyperparameters, threshold | v3's, unchanged (as in v5). No re-tuning, no weight search |
| Corpus split | Identical to v3 and v5. Every added URL is training-only, like v5's sign-in URLs, so the corpus test set does not move |
| v5's sign-in augmentation | Kept: 1,125 URLs at weight 0.15 |
| **A. Click-code augmentation** | New. See below |
| **B. Recent data, both classes** | New, weight 1. See below |

### A. Click-code augmentation (counterfactual, both classes)

Teach the model that a click code carries no information. The method appends codes to URLs **of both classes at the same rate**, rather than adding codes to legitimate URLs only. Adding them to one class would teach the opposite mistake: phishing links do arrive through ads and social posts.

- For a random 15% of the training URLs in each class (seed 42), add a copy with one click code appended. Training URLs here means the corpus development URLs, the sign-in URLs and B. Codes are drawn uniformly from `srsltid`, `gclid`, `fbclid`, `msclkid` and `ttclid`. A code joins with `&` if a query already exists, `?` otherwise, and goes before any `#fragment`.
- The copy keeps the original's label and weight. It is training-only.
- **Code values are synthetic**: random strings in each platform's typical shape (character set, length, known prefix such as `IwAR` for fbclid). They are not real identifiers. This is disclosed in the report. Evaluation codes use a different seed (2026) from training codes.

### B. Recent data, both classes

Adding only new phishing would teach the model that "recent-looking" means phishing. So both classes get recent URLs, in equal numbers.

- **Phishing:** the last OpenPhish community-feed snapshot of each day, **1 September to 26 November 2026**, from the feed's Git history. Cleaning follows `scripts/fetch_openphish_history.py`, with the following exclusions:
  - URLs that parse with the application's parser only;
  - not in the original snapshot, the corpus or v5's fresh set;
  - no registrable domain that occurs in the corpus or in v5's fresh set, so the drift test below shares no domain with training;
  - at most 3 URLs per registrable domain.
  - If more than **2,500** remain, a random 2,500 are kept (seed 42), so the 2020 corpus stays the majority of the training data.
- **Legitimate:** the same number of URLs from Common Crawl **CC-MAIN-2026-39** (September 2026, inside the phishing window). Domains must be:
  - Majestic Million domains ranked **1,001 or below**, which keeps the top-1,000 home-page probe clean;
  - none that appear in the corpus, in any sign-in collection log, in the phishing above or in the evaluation sets;
  - no public suffixes or shared hosting.
  - Capture rules: HTTP 200 HTML captures on the domain itself or its `www.` host, at most 3 distinct paths per domain, taken from a randomly chosen block of the domain's index entries (seed 42).
  - The pages are whatever the crawl fetched: home pages, articles, products, with or without query strings.

Labels are inferred, not checked by hand. A URL on an established domain's own host is taken as legitimate, and a URL from the feed as phishing. The same assumption applies to v4 and v5's data.

## Evaluation data (never trained on)

| Set | Role |
|---|---|
| **Drift test: v5's fresh OpenPhish set** (927 URLs, 27 Nov–13 Dec 2026, rebuilt from `data/augmentation/openphish_fresh_v5.commits.csv`) | Main drift check |
| **Fresh legitimate v6**: Common Crawl **CC-MAIN-2026-47** (November 2026) URLs **with a query string**, at most 3 per domain, on Majestic domains ranked 1,001 or below used nowhere else, target 500 | Real (not synthetic) query-string false alarms |
| **Tracking probe**: the 24 URLs from `docs/schema_2_1_protocol.md`, kept as a permanent regression check for every future model | Click codes on known pages |
| **Click-code invariance pairs**: every URL in the drift test, fresh legitimate v6 and the v5 sign-in pool, scored with and without each of 3 click codes (`srsltid`, `gclid`, `fbclid`) | Does adding a code change the verdict, in either class? |
| Corpus test set, original OpenPhish (300), v5 sign-in pool (397), Majestic top 1,000 | Comparison with v5 |

If index failures leave fewer than 300 URLs in fresh legitimate v6, the run stops and the shortfall is reported. The limit is not lowered.

### Change from the draft

The draft waited 21 days after fixing the plan to collect a new drift test set. To finish within the paper's timeline, v5's fresh set is used instead. It was never trained on, and it postdates every training URL. But it is **not untouched**: it was used to evaluate v5 and schema 2.1.0, and it is how the drift was found. No v6 setting is chosen by looking at it. All settings are fixed above, and there is no search. This is reported as a limitation.

## Deployment rule

The comparison is with **deployed v5** (5.0.0), rebuilt exactly as `scripts/evaluate_schema21.py` does. The gate is reproducing t37; if it fails, the run stops. The candidate is **A + B together**. v6 replaces v5 only if **all** of these hold at threshold 0.5:

1. **Tracking probe:** at most 2 of the 24 URLs flagged (v5: 24).
2. **Invariance, legitimate:** adding a click code flips the verdict to phishing on at most 5% of the (URL, code) pairs on legitimate URLs. The legitimate URLs are fresh legitimate v6 and the v5 sign-in pool, pooled; pairs are only counted where the URL alone is not flagged.
3. **Invariance, phishing:** recall on the drift test *with* a click code appended (all three codes, pooled) is at most 0.02 below recall *without* one. Adding a code must not hide phishing, which is what sank schema 2.1.0.
4. **Drift:** recall on the drift test rises by at least 5 points, with non-overlapping 95% Wilson intervals.
5. **No regression on old data:** corpus test PR-AUC falls by at most 0.01. Corpus test recall falls by at most 0.02. Original OpenPhish recall falls by at most 0.03. These are v4's and v5's limits, unchanged.
6. **Sign-in pages:** FPR on the v5 sign-in pool rises by at most 3 points.
7. **Real query strings:** FPR on fresh legitimate v6 is not above v5's (point estimate).

**One fallback, declared now.** If A + B fails, **A alone** is assessed once under conditions 1–3 and 5–7. For A alone, condition 4 becomes "drift-test recall falls by at most 0.03". Nothing else is tried. If both fail, v5 stays deployed and the result is reported as it is. B alone is also trained, for attribution only. All three models are reported whatever the outcome.

Also reported, without being conditions: Majestic top-1,000 home-page FPR, recall on phishing with sign-in vocabulary, and calibration.

## Data terms

OpenPhish community feed: non-commercial use only. The terms allow academic, independent or personal research and forbid passing the feed's data to third parties. They do not mention model training. Raw feed URLs are therefore never committed (only the commit lists that rebuild them) and never shown by the application. The report cites OpenPhish (www.openphish.com) with access dates. Common Crawl URLs are used under its terms of use. Majestic Million under CC BY 3.0.

## If v6 is accepted

Refit on everything the accepted candidate trained on, using the whole corpus, as for v3 and v5. Export as model version 6.0.0 with schema 2.0.0. Pass the backend validator. Then reassess the app's click-code note on the tracking probe and the invariance pairs: keep it, reword it, or retire it.

## Outcome (added after the run, 2026-12-16)

The rebuilt v5 reproduced its committed t37 results exactly, so the gate passed. Collected data:

- B: 2,500 phishing URLs and 2,448 legitimate URLs (2,500 collected; 52 dropped by cleaning).
- Fresh legitimate v6: 487 URLs (500 collected).

**Neither candidate met the rule, so v5 stays deployed** (`reports/v6/tables/t61`–`t63`).

**A + B failed 3 of 9 conditions:**

| Condition | v5 | A + B | Limit | Met |
|---|---|---|---|---|
| 1. Tracking probe flagged | 23 of 24 | 1 of 24 | ≤ 2 | yes |
| 2. Legitimate flip rate when a code is added | 83.7% | 6.7% | ≤ 5% | **no** |
| 3. Phishing recall, with code minus without | n/a | −0.017 | ≥ −0.02 | yes |
| 4. Drift-test recall | 69.5% [66.4, 72.4] | 84.1% [81.7, 86.4] | ≥ +5 pts, disjoint CIs | yes |
| 5a. Corpus test PR-AUC | 0.9388 | 0.9278 | ≥ −0.01 | **no** (−0.0110) |
| 5b. Corpus test recall | 0.8448 | 0.8587 | ≥ −0.02 | yes |
| 5c. OpenPhish recall, original | 0.900 | 0.927 | ≥ −0.03 | yes |
| 6. Sign-in FPR, v5 pool | 19.4% | 28.7% | ≤ +3 pts | **no** (+9.3) |
| 7. FPR, fresh legitimate v6 | 32.4% | 11.3% | ≤ v5 | yes |

**The fallback, A alone, failed 3 of 9:**

- Condition 1: 3 of 24 probe links flagged (limit 2).
- Condition 2: 9.5% legitimate flip rate (limit 5%).
- Condition 5c: original OpenPhish recall 0.867, a fall of 0.033 (limit 0.03).

No other model was tried.

**What the run shows** (reported, not used for any decision):

- **Recent data (B) helps.** It is the main source of the drift gain: B alone reaches 84.7% on the drift test. With the codes added as well, it is also the main cut in false alarms on real legitimate links with query strings, from 32.4% to 11.3%.
- **B also costs.** It raises false alarms on sign-in pages (19.4% to 28.7%) and on Majestic top-1,000 home pages (0.8% to 6.6%), and it lowers PR-AUC slightly.
- **The click-code copies (A) work for their target.** Probe flags fell from 23 to 1–3, and the flip rate from 84% to 7–10%. They stop short of the 5% limit.
- **v5 has a large gap of its own:** it flags 32.4% of real legitimate links with query strings, from sites ranked below 1,000. The app's established-site list does not cover those sites.

Note: v5 flags 23 of 24 probe links here because this is v5's evaluation model, trained on the development split. The deployed model, refit on all data, flags 24.

Any further attempt needs a new protocol, fixed in advance, with evaluation data this run did not use.
