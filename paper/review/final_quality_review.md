# Final quality review

2026-12-16. Covers `manuscript.docx`, `supplement.docx` and their LaTeX sources.

## Verdict

The manuscript is complete as a draft and its numbers agree with the result files. It is not ready to submit: the LaTeX version has not been compiled, and the authors must settle the points under "Left for the authors".

## Checks

| Check | Result |
|---|---|
| Numbers in the running text | 45 of 45 checked values match, with `review/verification/check_manuscript_numbers.py`. It also confirms the statements about model order and about intervals that exclude zero. Other typed numbers were compared by eye with their files |
| Table values | Generated from the CSV files. The related-work table is written by hand from the papers |
| New experiments use the original folds | Yes. The base model's repeated-CV mean is 0.93183 in both the original and the new run |
| Citations and references | All 56 entries cited, none missing. Verification in `reference_verification_report.md` |
| Figures, tables, cross-references | Static check passes for both documents |
| Abstract | 250 words |
| Word layout | Both files opened in Word, exported, and the pages viewed. 11 and 5 pages |
| LaTeX compilation | **Not done.** No LaTeX installation on this machine |
| Tests | Research repository 49 passed. Application backend 190 passed |
| Original results | No CSV under `reports/` changed. `fig15` was regenerated after the explanation fix |

## Where the main numbers come from

| Statement | File |
|---|---|
| Test result of the base model | `reports/tables/t34_key_results.csv`, `t16` |
| Model comparison | `reports/tables/t14`, `t15`, `t17`; `supplementary/results/s3_comparison.csv` |
| Leakage | `s4_leakage_summary.csv` |
| Precision by share of phishing | `s5_precision_by_base_rate.csv` |
| Format shares, query-string effect | `s2_format_shares.csv`, `s8_query_effect.csv` |
| Transfer | `s2_external_datasets.csv`, `s2_segments.csv`, `s7_character_transfer.csv` |
| Recent phishing | `s1_recent_phishing_recall.csv` |
| Repairs | `reports/v4`, `v5`, `schema21`, `v6`; `reports/tables/t65` |
| Attribution check | `s6_attribution_agreement.csv`; `research_audit.md`, finding 1 |

## Claims changed because of the new results

- The draft said the higher-scoring model gains more from leakage. The data show the reverse in PR-AUC (0.017 against 0.023) and no difference in accuracy. The claim was removed.
- The earlier leakage figure of 0.032 came from one partition. The mean over ten is 0.023, and the paper explains the difference.
- Both character models beat the base model on the benchmark. The paper says so and does not call the base model the best.
- The draft implied that query strings were the only property pointing the same way in all three corpora. The `www.` label and HTTPS do too, so the sentence was corrected.
- The drift claim was withdrawn. The two sets behind it had been sampled differently.

## Weak points a reviewer may raise

1. The test set was used several times, and the added experiments came after the main results. Both are stated.
2. The transfer comparison trains each model once. The network's results moved slightly between two trainings (test recall 85.8% and 85.0%).
3. The four rules were committed shortly before their results, two of them within about ten minutes. The commit times come from the author's own machine.
4. The benchmark is small and dates from about 2020.
5. The labels of the targeted legitimate pages were not checked by hand.
6. Recent phishing comes from one feed.

## Left for the authors

- Compile `main.tex` and `supplement.tex` and read the PDF.
- Read the whole text critically. AI tools drafted it, and the authors answer for it.
- Confirm or correct the AI statement in the acknowledgment.
- Write the author contributions and biographies. Only the headings are there.
- Choose the venue, then apply its template.
- Add the ORCID of the submitting author, in `main.tex`.
