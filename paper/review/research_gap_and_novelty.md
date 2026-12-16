# Research gap and novelty

2026-12-16. Based on the papers in `literature_review_matrix.md`. The search was targeted, not systematic, so "not found" is not proof of absence.

## What cannot be claimed as new

| Idea | Already shown by |
|---|---|
| Exact additive explanations for boosted trees | Lundberg, Erion and Lee 2018; SHAP's `approximate=True` gives the same numbers as our corrected code |
| Splitting phishing URLs by registrable domain | Hussain et al. 2027 |
| Phishing datasets contain format shortcuts | Butt et al. 2026; Hussain et al. 2027 |
| Scores collapse across datasets | Tsai et al. 2022; Butt et al. 2026; Rashid et al. 2024 |
| Legitimate login pages are missing from corpora | Sanchez-Paniagua et al. 2022 |
| Low precision at realistic phishing rates | Axelsson 2000; Dalton et al. 2025 |

## The gap

The papers above show *that* shortcuts exist, mostly as one large drop between two datasets. They say less about **which** collection choices cause errors, **how large** each effect is with intervals that respect domain clustering, and **what happens when someone tries to repair them**. Butt et al. name domain-disjoint splits, more corpora, tuned and character-level models, and data over time as open work.

## What this study can claim

1. **A measured account of domain leakage on a widely used benchmark**, for a feature model and a character model, repeated over ten partitions. Mean PR-AUC inflation is 0.023 and 0.017 (`s4_leakage_summary.csv`). The earlier single-partition figure of 0.032 was too high.
2. **Specific collection gaps tied to specific errors**: `www.`, missing query strings, missing sign-in pages, and bare home pages among recent phishing. Each has its own targeted test set.
3. **Four repair attempts judged by rules committed before the results.** One passed and three failed. The failures show that repairing one gap moved errors to another kind of page.
4. **Recent-phishing recall depends on the sampling rule.** The same 29 October 2026 feed gives a recall of 0.898 uncapped and 0.815 with at most three URLs per domain.
5. **An additivity check does not validate an explanation.** Our own code passed it with wrong attributions. Comparison with a reference implementation found the fault.

Points 2 and 3 are the strongest. Point 5 is a small practical lesson and should stay small in the paper.

## Added after the external datasets were analysed

- **Missing query strings in three corpora.** Before cleaning, query strings occur in 3.4%, 0.06% and 0.0% of the legitimate URLs of the benchmark, PhreshPhish and PhiUSIIL, against 23.8%, 24.0% and 6.1% of the phishing URLs (`supplementary/results/s2_format_shares.csv` holds the shares after cleaning). The PhreshPhish authors state that they removed personal information from the benign class only, and query parameters with it.
- **What the gap costs** (`s8_query_effect.csv`). The same configuration trained on PhreshPhish flags 99.8% of 487 legitimate links with a query string and 3.1% of the same links without it. Trained on the benchmark: 38.8% and 20.5%. Trained on PhiUSIIL: 100% and 95.1%.

- **The benchmark winner does not win elsewhere** (`s3_comparison.csv`, `s7_character_transfer.csv`). The character n-gram model beats the base model by 0.024 PR-AUC in grouped cross-validation, and has the lowest ROC-AUC of three models on both external datasets. The character network is better than the base model on one and worse on the other.

We found no earlier report of the query-string effect on lexical detectors. The query-string effect is now the most specific result in the paper. The experiment was suggested by the format shares, so it is exploratory, and the paper says so.

## Statements to avoid

- "First", "novel method", "state of the art", "outperforms [paper]".
- "Generalises" without naming the dataset and the result.
- "Drift" as an explanation of the recall differences. The data show variation, not a trend, and cannot separate time from sampling.
- "Best model". A character n-gram model and a character network both score higher than the study's model on the benchmark (`s3_comparison.csv`).
