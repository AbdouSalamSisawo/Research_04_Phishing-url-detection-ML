# Critical review of the current manuscript

Written as a reviewer for a machine-learning or security journal would see it, 2026-12-16. Evidence for numbered findings is in `research_audit.md`.

**Recommendation as it stands: major revision, with a real risk of rejection.** The evaluation work is careful and unusually open. The claimed main contribution is already known and its implementation has an error, there is one labelled corpus, and no published detector is compared.

## What is strong

- Training and test sets share no registrable domain, and this holds under the full Public Suffix List.
- Confidence intervals resample domains, and model comparison uses a corrected test.
- Leakage is measured, not just warned about: about 49% of URLs sit on seen domains, and PR-AUC rises by about 0.03.
- The `www.` shortcut is identified, traced to data collection, and removed at a measured cost of 0.006 PR-AUC.
- Failed experiments are reported with the rules that rejected them.
- Everything needed to rebuild the main result is public, and it does rebuild.

## What is weak

| Issue | What a reviewer will say | Action |
|---|---|---|
| Explanation claim | Known since 2018 and available in SHAP | Withdraw the novelty claim; cite and compare with SHAP |
| Explanation error (finding 1) | The reported attributions are wrong | Correct, regenerate, disclose |
| Drift claim (finding 2) | One month apart and sampled differently | Re-date and reframe, or re-measure |
| Single labelled corpus | 11,203 URLs from about 2020, balanced | Add at least one external labelled dataset |
| No published baseline | Only scikit-learn learners and a hand-written rule | Add a character-level model and one recent detector |
| Neural network dropped after defaults | It was second before tuning | Tune it, or narrow the claim |
| Repeated use of the test set | Called "used once" while five decisions involved it | State the history; treat later results as comparisons |
| "Pre-registered" | No registry, and the v3 rule has no dated evidence | Say "pre-specified" |
| Practical claims | Precision at realistic phishing rates is low | Add a base-rate analysis |

## Claims to remove, narrow or keep

| Current claim | Verdict |
|---|---|
| "We extend exact decision-path decomposition to gradient-boosted trees" | Remove |
| "This removes the usual trade-off between accuracy and explainability" | Remove |
| "Significantly better than every other family" | Narrow to the three tuned alternatives, and report the test-set tie |
| "Every feature's contribution averages to zero" | False as implemented; true after the correction, over the training data the trees were fitted on |
| "90% against 70% points to drift" | Remove in its present form |
| "Well-calibrated scores" | Narrow to "on a balanced, in-distribution test set" |
| "No decision flips" under free edits | Keep as a design property |
| Leakage inflates PR-AUC by about 0.03 | Keep, for this corpus; add an interval |
| `www.` artefact and 24-27% flips | Keep |
| Sign-in and query-string false alarms | Keep; this is a useful and under-reported result |

## Writing and structure

- **Abstract:** over 500 words. Aim for 150-250. Nearly half describes v4 to v6.
- **Version story:** v4, v5, schema 2.1.0 and v6 fill the longest results section and compete with the main study. Keep v5 and a summary table in the paper; move the protocols and full tables to supplementary material.
- **Related work:** about 440 words, and none of the seven supplied papers is cited. The newest technical reference is from 2023.
- **Introduction:** frames requirements as product needs. Frame them as research problems.
- **Missing:** a notation table, a comparison table of prior work, and effect sizes beside the p-values.
- **Repetition:** the headline numbers appear in the abstract, results, discussion and conclusion.
- **References:** by the repository's own note, all but one were written from memory and are unverified.

## Where the literature leaves a gap

Based on a partial reading of the seven papers:

| Paper | Why it matters here |
|---|---|
| ExpertFusion (Expert Syst. Appl., 2027) | **Closest.** URL-only, splits grouped by registered domain, calibration, unknown phishing rates, 24 cross-dataset tests. It means grouped splitting and calibration cannot be claimed as new |
| Anti-APhish (Expert Syst. Appl., 2026) | Held-out later data and adversarial URLs at a scale this study does not reach |
| LSTM Siamese network (Knowl.-Based Syst., 2025) | Uses SHAP on URL tokens; its "cross-domain" test means unseen sectors, not registrable domains |
| D-PhishNet (Comput. Netw., 2025) | Uses page HTML, so not directly comparable; tests on newly collected data |
| MDP-KNN (Syst. Soft Comput., 2026) | Reports 99% accuracy; the passages read describe no domain-grouped split. Its listed features include page and domain-record data |
| Real-time ML/DL (Procedia Comput. Sci., 2026) | Lexical features with 92.3% accuracy; useful context only |
| PhishEvolve (Softw. Impacts, 2026) | A software description; marginal relevance |

None of their scores can be compared directly with ours, because data, features and splits differ.

**The gap this study can defend:** how shortcuts created by data collection (domain overlap, `www.`, missing query strings, missing sign-in pages) distort measured performance of lexical detectors, and which of them survive attempts at repair. Phase 2 must test this against the wider literature.

## Experiments that would most improve the paper

All need the authors' approval. In order of value:

1. Correct the explanation code and regenerate the affected outputs. Required.
2. Re-measure recall on recent phishing with one sampling rule for every period. Required if any claim about time stays.
3. Test v3 on one or two external labelled URL datasets with domain overlap removed.
4. Add a character-level baseline and a tuned neural network under the same folds.
5. Compare the corrected path attributions with TreeSHAP. On 500 test URLs, the top feature agreed for 80% (v3) and 76% (v5).
6. Add intervals for the leakage effect, and precision at several phishing rates.

## Suitability for a journal

Not ready to submit. With items 1 to 4 done, it becomes a credible evaluation-methodology paper. Without an external dataset and a published baseline, a selective IEEE journal is likely to reject it.
