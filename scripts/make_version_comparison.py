"""One table comparing every model version on the same evaluation sets (reports/tables/t65).

Every number is read from a committed results table; nothing is recomputed. Rows: v3 (study model),
v5 (deployed), schema 2.1.0 (click codes ignored at inference, on v5), and v6's three arms. All
use the same domain-disjoint corpus test split. v4 is left out of the table because its reference
run used a different split (its v3 reference scores PR-AUC 0.9496, not 0.9451): see
reports/v4/tables/t37_v4_deployment_rule.csv.

"--" means the version was not measured on that set.

    python scripts/make_version_comparison.py
"""
import json
from pathlib import Path

import pandas as pd

ML = Path(__file__).resolve().parent.parent
R = ML / "reports"

t16 = pd.read_csv(R / "tables/t16_test_metrics_with_ci.csv").set_index("metric")["estimate"]
v5_37 = pd.read_csv(R / "v5/tables/t37_v5_deployment_rule.csv").set_index("condition")
v5_36 = pd.read_csv(R / "v5/tables/t36_signin_checks.csv")
s21 = pd.read_csv(R / "schema21/tables/t52_schema21_all_metrics.csv", index_col=0)
s21_probe = pd.read_csv(R / "schema21/tables/t50_tracking_probe.csv")
v6 = pd.read_csv(R / "v6/tables/t63_v6_all_metrics.csv", index_col=0)
v6_out = json.loads((R / "v6/tables/outcome.json").read_text(encoding="utf-8"))

maj = v5_36[v5_36["data"].str.startswith("Majestic")].iloc[0]
NA = float("nan")

COLS = ["version", "status", "corpus test PR-AUC", "corpus test recall", "corpus test FPR",
        "OpenPhish 2025 recall (n=300)", "OpenPhish Nov-Dec 2026 recall (n=927)",
        "sign-in pages FPR (n=397)", "legitimate links with query strings FPR (n=487)",
        "Majestic top-1,000 home pages FPR (n=487)", "click-code probe flagged (of 24)"]


def v6_row(arm, status):
    c = v6[arm]
    return [f"v6 {arm}" if arm != "v5 (reference)" else "v5", status, c["corpus test PR-AUC"],
            c["corpus test recall"], c["corpus test FPR"], c["OpenPhish, original recall"],
            c["drift test (v5 fresh OpenPhish) recall"], c["v5 sign-in pool FPR"], c["fresh legitimate v6 FPR"],
            c["Majestic top 1,000 (not in training) FPR"], c["tracking probe flagged (of 24)"]]


rows = [
    ["v3", "study model; replaced by v5", t16["pr_auc"], t16["recall"], 1 - t16["specificity"],
     v5_37.loc["4. OpenPhish recall, original", "reference (v3)"],
     v5_37.loc["5. OpenPhish recall, fresh", "reference (v3)"],
     v5_37.loc["1. sign-in FPR, v5 pool", "reference (v3)"], NA, maj["reference_rate"], NA],
    v6_row("v5 (reference)", "deployed (5.0.0)"),
    ["schema 2.1.0", "rejected (corpus recall fell)", s21.loc["corpus test PR-AUC", "schema 2.1.0"],
     s21.loc["corpus test recall", "schema 2.1.0"], s21.loc["corpus test FPR", "schema 2.1.0"],
     s21.loc["OpenPhish, original recall", "schema 2.1.0"], s21.loc["OpenPhish, fresh recall", "schema 2.1.0"],
     s21.loc["v5 sign-in pool FPR", "schema 2.1.0"], NA,
     s21.loc["Majestic top 1,000 (not in training) FPR", "schema 2.1.0"],
     int(s21_probe[s21_probe["schema"] == "2.1.0"]["flagged"].sum())],
    v6_row("A", "rejected (fallback)"),
    v6_row("B", "attribution only"),
    v6_row("A+B", "rejected (candidate)" if v6_out["accepted"] is None else "accepted"),
]
t = pd.DataFrame(rows, columns=COLS)
for c in COLS[2:]:
    t[c] = pd.to_numeric(t[c], errors="coerce").astype(float)
t[COLS[2:]] = t[COLS[2:]].astype(object)
t[COLS[2:-1]] = t[COLS[2:-1]].map(lambda x: "--" if pd.isna(x) else round(float(x), 4))
t[COLS[-1]] = t[COLS[-1]].map(lambda x: "--" if pd.isna(x) else int(x))
t.to_csv(R / "tables/t65_model_versions.csv", index=False)
print(t.to_string(index=False))
print("\nNotes: schema 2.1.0's probe count uses the deployed model; v5's 23 of 24 is its evaluation model "
      "(the deployed refit flags 24). v3 corpus FPR = 1 - specificity (t16).")
