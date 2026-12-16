# Manuscript strategy

2026-12-16. Venue facts were checked on that date. Fees and metrics change, so check them again before submission.

## The paper in three sentences

A lexical phishing detector learns the differences between the two collections it was trained on, and some of those differences have nothing to do with phishing. We measure several of them on a common benchmark and two other corpora, with tests that each isolate one gap. Four attempts to repair the detector by changing its data or input were judged by rules fixed in advance: one passed and three failed, mostly because the errors moved elsewhere.

The detector and the web application are the object of study, not the contribution. The application appears once, under code availability.

## Research questions

| | Question | Evidence |
|---|---|---|
| RQ1 | How much does shared-domain leakage inflate scores, for a feature model and a character model? | S3, S4 |
| RQ2 | Which collection differences does the model pick up, and what errors do they cause? | S2 format shares, S8, sign-in and home-page tests |
| RQ3 | Does performance carry over to other datasets and to recent phishing? | S1, S2, S7 |
| RQ4 | Can targeted data repair the errors without creating new ones? | Rules and results for v4, v5, schema 2.1.0, v6 |

S1 to S8 are defined in `supplementary/PROTOCOL.md`.

## What each version is for

| Project name | Name in the paper | Role |
|---|---|---|
| v1, v2 | not named | Early feature set. Mentioned only to say that the test partition had been used before |
| v3 | Base model | The detector studied in RQ1 to RQ3, and the reference for the repairs |
| v4 | R1 | Rejected repair. Fixed sign-in pages, lost recall |
| v5 | R2 | The accepted repair. Also the deployed model |
| schema 2.1.0 | R3 | Rejected repair. Narrow failure of one condition |
| v6 | R4 | Rejected repair. Large gains, with new false alarms on sign-in and home pages |

Version numbers are left out of the article because they mean nothing to its readers.

## Where the material goes

| Article | Supplement | Left out, kept in the repository |
|---|---|---|
| Datasets and sizes | Conditions and outcomes of the four rules | Cost and latency |
| Tuned models, including three added baselines | Ten default models | Learning curve |
| Leakage over ten repetitions | Hyperparameters | Risk bands |
| Format shares and the query-string experiment | Feature-family ablation | Feature importance rankings |
| Transfer to two corpora, recent phishing | Robustness to harmless edits | Application design and screenshots |
| The four repairs | Errors by segment | Local explanation examples |
| A short check of the attributions | Feature list | |

Three figures: study design, query-string effect, and the movement of errors under repair. Each shows something the tables do not show at a glance.

## Limitations the paper states

Labels are inherited. The test set was used for several decisions. The added baselines, external datasets and query-string experiment came after the main results. The rule that chose the base model was dated before its results, but gradient boosting became eligible only after an earlier run had shown it in the lead. The benchmark is small and old. The CNN is our implementation. Recent phishing comes from one feed. Adaptive attackers were not studied.

## Likely reviewer objections

| Objection | Answer in the paper |
|---|---|
| Shortcuts in phishing data are known | Agreed and cited. The paper isolates individual gaps and reports attempted repairs |
| The model is not state of the art | The paper does not claim it. Two character models beat it on the benchmark, and the paper says so. The n-gram model is then the weakest of the three on both external datasets |
| The query-string test is post hoc | Stated. The paired design compares the same pages with and without the string |
| Only one model family was repaired | Stated as a limit |
| Single feed for recent phishing | Stated as a limit |

## IEEE journals to consider

Quartiles are SCImago (SJR) 2025, best category. No final choice is made here.

| Journal | Fit | Access and cost (USD) | SJR 2025 | Length | Main risk |
|---|---|---|---|---|---|
| IEEE Access | Good. Broad scope, accepts negative results | Open access, 2,160 in 2026 and 2,245 in 2027 | 0.884, Q1 | No limit, under 20 pages advised | Accept-or-reject decision with little chance to revise. IEEE reports acceptance of roughly 20 to 30% |
| IEEE Open Journal of the Computer Society | Good. Computing, includes security and machine learning | Open access, 2,160 | 1.364, Q1 | Not confirmed | Newer journal, fewer security readers |
| IEEE Open Journal of the Communications Society | Weaker. The link to communications must be argued | Open access, 2,160 | 1.723, Q1 | No limit | Scope rejection |
| IEEE Trans. Network and Service Management | Moderate | Free to publish, or paid open access | 1.389, Q1 | 10 pages, then 220 per page | Wants a management or operations angle |
| IEEE Trans. Dependable and Secure Computing | Good topic | Free to publish, or 2,800 for open access | 1.758 (quartile not recorded) | 12 pages, then 220 per page | Expects a stronger technical contribution |
| IEEE Trans. Information Forensics and Security | Good topic | Free to publish, or paid open access | 2.193, Q1 | 10 pages, then 220 per page | Most selective of the list |

IEEE charges no submission fee. **The cost matters here because the work has no funding.** The three Transactions can be published without an open-access fee if the page limit is kept. IEEE offers discounts to members and to authors in some countries; whether Malaysia qualifies was not confirmed.

On fit alone, IEEE Access and the Open Journal of the Computer Society are the most realistic. If no fee can be paid, TDSC or TNSM is the route, with a higher chance of rejection.

IEEE Access also needs: its own template with a matching PDF, 3 to 10 keywords, author biographies, and a public ORCID for the submitting author.

## Questions answered by the authors

1. Selection rule of v3: settled from the git history. See `model_version_evidence_map.md`.
2. Article fee: Qudrattullah Omerkhel will confirm.
3. Qudrattullah Omerkhel will submit. The ORCID is a placeholder for now.
4. The AI statement stays, with small corrections. The authors may edit it.
5. Author contributions and biographies are headings only for now.
6. The spelling "Qudrattullah Omerkhel" is confirmed.
7. The code is under the MIT licence.
