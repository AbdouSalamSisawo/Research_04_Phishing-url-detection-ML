# Literature review matrix

Compiled 2026-12-16. Reported scores are copied from each paper and **cannot be ranked against each other or against this study**: the data, features, class balance and splits all differ. "Not stated" means that the passages read do not say.

## The seven supplied papers

For each, the data, protocol, results and limitations sections were read in full.

| Paper | Input and method | Data and split | Reported result | What limits the claim | Use in our paper |
|---|---|---|---|---|---|
| Anitha et al., *Syst. Soft Comput.* 9:200546, 2026 | 111 features, some from page and domain records; Markov decision process with k-NN | 88,647 records (58,000 legitimate, 30,647 phishing); 70/15/15 | Accuracy 99.010% | No domain-grouped split is described. The same 99.010% is given for two datasets. Inputs go beyond the URL | Example of a near-perfect score without a domain-grouped split |
| Sruthi K and Manohar Naik S, *Knowl.-Based Syst.* 329:114271, 2025 | URL pairs; LSTM Siamese network | Pairs from ISCX, Kaggle and PhiUSIIL; 80/20 | Accuracy 99.68%; 96.43% on unseen sectors | "Cross-domain" means unseen industry sectors, not unseen registrable domains. Baseline scores come from other papers and other data | Shows why the term "cross-domain" needs defining |
| Zhang et al. (Anti-APhish), *Expert Syst. Appl.* 331:133324, 2026 | Adversarial URL generation and training | 500,000 per class, 2023-2026 | 99.14% with no adversarial URLs; 64.12% at 50% adversarial without augmentation, 97.57% with it | Generation rules rely on known attack patterns | High clean accuracy can hide weak behaviour under shift |
| Jiang et al. (D-PhishNet), *Comput. Netw.* 271:111648, 2025 | URL plus page HTML; two-branch network | Three sets, one collected by the authors (5,000 per class, Oct-Dec 2024) | See paper | Needs the page, so it answers a different question | Contrast with URL-only detection |
| Hussain et al. (ExpertFusion), *Expert Syst. Appl.* 333:134089, 2027 | URL only; fusion of several calibrated experts | Splits grouped by registered domain; 24 source-to-target tests | ROC-AUC 96.23; accuracy 92.39; recall 86.39 | Classifiers given only nuisance features still reach AUC 0.829-0.947. The target dataset explains far more variation than the source (18.7 against 1.09 F1 points) | **Closest of the seven.** Grouped splits, calibration and cross-dataset testing already exist |
| Dam et al. (PhishEvolve), *Softw. Impacts* 29:100858, 2026 | Software package | Describes a tool; experiments are in a companion paper | None of its own | Software description | Reproducibility context only |
| Bhanu Prasad et al., *Procedia Comput. Sci.* 283:4859-4879, 2026 | Lexical features; classical and deep models | Custom threat-intelligence data | Text: random forest accuracy 92.3%, AUC 0.95 | **Text and figures disagree.** Figures show a 10-URL test with no true negatives and AUC 0.50; its own table says "needs balanced evaluation" | Do not quote its scores as evidence |

## Closest work found by search

| Paper | What it already shows | What it leaves open |
|---|---|---|
| **Butt et al., *IJACSA* 17(11):1170-1181, 2026** | PhiUSIIL against a Kaggle set. Seven format features alone reach 0.993 macro-F1. XGBoost falls from 0.999 to 0.147 when transferred. Every legitimate PhiUSIIL URL starts `https://www.` and has no path | Random URL-level splits; two corpora; untuned models; no character models; no independent data over time (its own stated limitations) |
| Karthikeyan et al., arXiv:2612.17509, Dec 2026 | On certificate-transparency domains, about two thirds of naive accuracy comes from corpus construction | Works on domain names, not full URLs |
| Mia et al., NSysS 2024, pp. 137-145 | Feature importance and usefulness change between datasets | No repair of the cause |
| Tsai et al., arXiv:2202.10027 | URLNet and similar models fall from about 99% to about 65% on real queries | Short paper; focuses on a debiasing loss |
| Kulkarni et al., arXiv:2401.08363 | Bias in page-based phishing datasets and ways to reduce it | Page content, not URLs |
| Dalton et al. (PhreshPhish), arXiv:2507.10854 | Large recent dataset that limits leakage; tests at base rates of 0.05-5% | Page models; no lexical study |
| Sabir et al., *IEEE TDSC*, early access | Phishing URL detectors are unreliable under realistic edits | Does not trace failures to data collection |
| Rashid et al., *Comput. Netw.* 245:110398, 2024 | Domain adaptation improves transfer between URL datasets | Adapts to shift; does not measure its source |
| Sanchez-Paniagua et al., *IEEE Access* 10:42949-42960, 2022 | Home-page-only legitimate data gives a false picture; login URLs are needed | We confirm this on another corpus and measure what repairing it costs |
| Hannousse and Yahiouche, *Eng. Appl. Artif. Intell.* 104:104347, 2021 | Built the benchmark used here | Official split shares domains between its parts |

## Themes

**High scores on one dataset say little about another.** Tsai et al., Butt et al. and Hussain et al. all show large drops or large differences between targets. Scores near 99% without a stated domain-grouped split should be read with that in mind.

**Datasets carry signatures of how they were collected.** Butt et al. (URL format), Hussain et al. (nuisance features) and Karthikeyan et al. (certificate streams) reach this conclusion independently. Torralba and Efros (2011) and Geirhos et al. (2020) describe the general problem.

**Legitimate URLs are the weak side of most corpora.** Sanchez-Paniagua et al. showed it for login pages. Query strings and click codes have had little attention in the papers found.

**Reporting failed repairs is rare.** None of the papers above reports a rejected retraining under a rule fixed beforehand.
