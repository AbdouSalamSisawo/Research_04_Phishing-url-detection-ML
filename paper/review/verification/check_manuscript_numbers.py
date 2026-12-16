"""Check the numbers typed in the running text against the result files. Run from the repository root."""
import re
from pathlib import Path

import pandas as pd

S, R = Path("supplementary/results"), Path("reports")
text = " ".join(p.read_text(encoding="utf-8") for p in sorted(Path("paper/sections").glob("0*.tex")))
text = re.sub(r"\s+", " ", text.replace("\\%", "%").replace("--", "-"))
rd = lambda f: pd.read_csv(S / f"{f}.csv")  # noqa: E731
pc, f3 = lambda v: f"{100 * v:.1f}%", lambda v: f"{v:.3f}"
s1, s2, s3, s4 = rd("s1_recent_phishing_recall"), rd("s2_external_datasets"), rd("s3_comparison"), rd("s4_leakage_summary")
seg, s5, s6, s7, s8 = rd("s2_segments"), rd("s5_precision_by_base_rate"), rd("s6_attribution_agreement").iloc[0], rd("s7_character_transfer"), rd("s8_query_effect")


def one(d, col, **k):
    for a, b in k.items():
        d = d[d[a] == b]
    assert len(d) == 1, k
    return d[col].iloc[0]


NG, SEP, SNAP = "character n-gram", "OpenPhish, 1 Sep to 26 Nov 2026", "29 Oct 2026 snapshot"
hg, ngl = "histogram gradient boosting", "character n-gram logistic regression"
v = {
    "PhreshPhish ROC-AUC": f3(one(s2, "estimate", dataset="PhreshPhish test", model="v3", metric="roc_auc")),
    "PhreshPhish recall": pc(one(s2, "estimate", dataset="PhreshPhish test", model="v3", metric="recall")),
    "PhreshPhish FPR": pc(one(s2, "estimate", dataset="PhreshPhish test", model="v3", metric="fpr")),
    "PhreshPhish own ROC-AUC": f3(one(s2[s2["model"].str.startswith("trained")], "estimate", dataset="PhreshPhish test", metric="roc_auc")),
    "reverse PhreshPhish": f3(one(s2, "estimate", dataset="corpus test set, trained on PhreshPhish test", metric="roc_auc")),
    "reverse PhiUSIIL": f3(one(s2, "estimate", dataset="corpus test set, trained on PhiUSIIL", metric="roc_auc")),
    "home-page recall PP": pc(one(seg, "recall", dataset="PhreshPhish test", model="v3", segment="bare home page")),
    "other recall PP": pc(one(seg, "recall", dataset="PhreshPhish test", model="v3", segment="other")),
    "home-page recall PhiUSIIL": pc(one(seg, "recall", dataset="PhiUSIIL", model="v3", segment="bare home page")),
    "other recall PhiUSIIL": pc(one(seg, "recall", dataset="PhiUSIIL", model="v3", segment="other")),
    "snapshot capped recall": pc(one(s1, "recall_cap3", period=SNAP, model="v3")),
    "n-gram gain": f3(-one(s3, "difference_from_v3", model=ngl)),
    "CNN gain": f3(-one(s3, "difference_from_v3", model="character CNN")),
    "n-gram Holm p": f3(one(s3, "p_holm", model=ngl)),
    "CNN Holm p": f3(one(s3, "p_holm", model="character CNN")),
    "MLP p": f"{one(s3, 'p_holm', model='tuned MLP'):.2f}",
    "leakage base": f3(one(s4, "inflation_mean", model=hg, metric="pr_auc")),
    "leakage n-gram": f3(one(s4, "inflation_mean", model=ngl, metric="pr_auc")),
    "seen share": pc(one(s4, "seen_share_random", model=hg, metric="pr_auc")),
    "base seen": pc(one(s4, "accuracy_seen_random", model=hg, metric="pr_auc")),
    "base unseen": pc(one(s4, "accuracy_unseen_random", model=hg, metric="pr_auc")),
    "n-gram seen": pc(one(s4, "accuracy_seen_random", model=ngl, metric="pr_auc")),
    "n-gram unseen": pc(one(s4, "accuracy_unseen_random", model=ngl, metric="pr_auc")),
    "CNN PhreshPhish": f3(one(s7, "estimate", set="PhreshPhish test", model="character CNN", metric="roc_auc")),
    "CNN PhiUSIIL": f3(one(s7, "estimate", set="PhiUSIIL", model="character CNN", metric="roc_auc")),
    "base PhiUSIIL": f3(one(s7, "estimate", set="PhiUSIIL", model="v3", metric="roc_auc")),
    "recent n-gram": pc(one(s7, "estimate", set=SEP, model=NG, metric="recall")),
    "recent CNN": pc(one(s7, "estimate", set=SEP, model="character CNN", metric="recall")),
    "recent base": pc(one(s7, "estimate", set=SEP, model="v3", metric="recall")),
    "sign-in n-gram": pc(one(s7, "estimate", set="Sign-in pages", model=NG, metric="fpr")),
    "query n-gram": pc(one(s7, "estimate", set="Legitimate URLs with query strings", model=NG, metric="fpr")),
    "home n-gram": pc(one(s7, "estimate", set="Majestic home pages", model=NG, metric="fpr")),
    "query PP with": pc(one(s8, "fpr", trained_on="PhreshPhish", pages="with query string")),
    "query PP without": pc(one(s8, "fpr", trained_on="PhreshPhish", pages="same URLs, query string removed")),
    "query benchmark with": pc(one(s8, "fpr", trained_on="Labelled corpus", pages="with query string")),
    "query benchmark without": pc(one(s8, "fpr", trained_on="Labelled corpus", pages="same URLs, query string removed")),
    "SHAP top-1": pc(s6["top1_agreement"]), "SHAP top-3": pc(s6["top3_overlap"]), "SHAP sign": pc(s6["sign_agreement_top3"]),
}
for name, f in (("R1", "v4/tables/t37_v4_deployment_rule.csv"), ("R2", "v5/tables/t37_v5_deployment_rule.csv"), ("R4", "v6/tables/t61_v6_deployment_rule_AB.csv")):
    d = pd.read_csv(R / f)
    r = d[d["condition"].str.contains("sign-in FPR")].iloc[0]
    v[f"{name} sign-in before"], v[f"{name} sign-in after"] = pc(r.iloc[1]), pc(r.iloc[2])
bad = {k: x for k, x in v.items() if x not in text}
# statements about order and intervals
roc = s7[s7["metric"] == "roc_auc"].pivot(index="set", columns="model", values="estimate")
assert roc.loc["Corpus test set"].idxmax() == NG and (roc.loc[["PhreshPhish test", "PhiUSIIL"]].idxmin(axis=1) == NG).all()
for st, m, a in ([(x, NG, "roc_auc") for x in roc.index] + [("PhreshPhish test", "character CNN", "roc_auc"), ("PhiUSIIL", "character CNN", "roc_auc"), (SEP, NG, "recall"), (SEP, "character CNN", "recall"),
                 ("Sign-in pages", NG, "fpr"), ("Legitimate URLs with query strings", NG, "fpr"), ("Majestic home pages", NG, "fpr")]):
    q = s7[(s7["set"] == st) & (s7["model"] == m) & (s7["metric"] == a)].iloc[0]
    assert q["d_low"] * q["d_high"] > 0, (st, m, a)
print(f"{len(v) - len(bad)} of {len(v)} values found in the text; order and interval statements hold")
if bad:
    raise SystemExit(f"not found: {bad}")
