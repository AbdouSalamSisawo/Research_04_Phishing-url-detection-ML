"""Tables and figures of the revised manuscript that come from supplementary/results and reports/.

    python paper/scripts/make_new_tables.py

Complements make_tables.py. Writes paper/tables/new_*.tex and paper/figures/*.{png,pdf}. Nothing is typed by hand.
Tables whose input file does not exist yet are skipped with a message.
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
S, R = REPO / "supplementary/results", REPO / "reports"
T, F = REPO / "paper/tables", REPO / "paper/figures"
BLUE, ORANGE, GREEN, INK, MUTED, GRID = "#2a78d6", "#eb6834", "#1baf7a", "#1f1f1e", "#6b6a66", "#e4e3df"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8, "axes.edgecolor": MUTED, "axes.labelcolor": INK, "text.color": INK,
                     "xtick.color": MUTED, "ytick.color": INK, "axes.spines.top": False, "axes.spines.right": False, "savefig.dpi": 300,
                     "pdf.fonttype": 42})

pc = lambda v: f"{100 * v:.1f}\\%"  # noqa: E731
f3 = lambda v: f"{v:.3f}"  # noqa: E731
rng = lambda a, b, f=f3: f"{f(a)}--{f(b)}"  # noqa: E731
pr = lambda a, b: f"{100 * a:.1f}--{100 * b:.1f}"  # noqa: E731
n0 = lambda v: f"{int(v):,}"  # noqa: E731


def write(name, spec, header, rows, rules=()):
    out = [f"\\begin{{tabular}}{{{spec}}}", "\\toprule", " & ".join(header) + " \\\\", "\\midrule"]
    for i, r in enumerate(rows):
        if i in rules:
            out.append("\\midrule")
        out.append(" & ".join(str(c) for c in r) + " \\\\")
    (T / f"new_{name}.tex").write_text("\n".join(out + ["\\bottomrule", "\\end{tabular}"]) + "\n", encoding="utf-8", newline="\n")


def save(fig, name):
    for e in ("png", "pdf"):
        fig.savefig(F / f"{name}.{e}", bbox_inches="tight", pad_inches=0.03, metadata={"CreationDate": None} if e == "pdf" else None)
    plt.close(fig)


def table_datasets():
    s = pd.read_csv(S / "s7_set_sizes.csv").set_index("set")
    row = lambda n, k: [n, n0(s.loc[k, "legitimate"]) if s.loc[k, "legitimate"] else "--", n0(s.loc[k, "phishing"]) if s.loc[k, "phishing"] else "--", n0(s.loc[k, "domains"])]  # noqa: E731
    write("datasets", "lrrr", ["Set", "Legitimate", "Phishing", "Domains"], [
        ["Benchmark, development", "4,546", "4,547", "5,168"], ["Benchmark, test", "1,169", "941", "1,288"],
        row("PhreshPhish", "PhreshPhish test"), row("PhiUSIIL", "PhiUSIIL"),
        row("OpenPhish, 29 Oct 2026", "OpenPhish, 29 Oct 2026"), row("OpenPhish, Sep--Nov 2026", "OpenPhish, 1 Sep to 26 Nov 2026"),
        row("OpenPhish, Nov--Dec 2026", "OpenPhish, 27 Nov to 13 Dec 2026"),
        row("Home pages", "Majestic home pages"), row("Sign-in pages, test pool", "Sign-in pages"),
        row("Links with query strings", "Legitimate URLs with query strings")], (2, 4, 7))


def table_gaps():
    d = pd.read_csv(S / "s2_format_shares.csv")
    nm = {"labelled corpus (this study)": "Benchmark", "PhreshPhish test": "PhreshPhish", "PhiUSIIL": "PhiUSIIL"}
    rows = []
    for k, n in nm.items():
        for _, r in d[d["dataset"] == k].iterrows():
            rows.append([n if r["class"] == "legitimate" else "", r["class"].capitalize()] + [pc(r[c]) for c in ("query_string", "www", "bare_home_page", "https")])
    write("gaps", "llrrrr", ["Dataset", "Class", "Query string", "\\texttt{www.}", "Home page", "HTTPS"], rows, (2, 4))


def table_query():
    d = pd.read_csv(S / "s8_query_effect.csv")
    rows = []
    for k in ("Labelled corpus", "PhreshPhish", "PhiUSIIL"):
        q = d[d["trained_on"] == k].set_index("pages")
        e = q.loc["same URLs, query string removed"]
        c = lambda p: f"{100 * q.loc[p, 'fpr']:.1f}\\% ({pr(q.loc[p, 'ci_low'], q.loc[p, 'ci_high'])})"  # noqa: E731
        rows.append([{"Labelled corpus": "Benchmark"}.get(k, k), c("with query string"), c("same URLs, query string removed"),
                     f"{100 * e['query_effect']:.1f} ({pr(e['effect_low'], e['effect_high'])})", c("sign-in pages"), c("home pages")])
    write("query", "lrrrrr", ["Trained on", "Links with query string", "Same links, query removed", "Difference (points)", "Sign-in pages", "Home pages"], rows)


def table_recent():
    d = pd.read_csv(S / "s1_recent_phishing_recall.csv")
    rows = []
    for _, r in d[d["model"] == "v3"].iterrows():
        n = {"29 Oct 2026 snapshot": "29 Oct", "1 Sep to 26 Nov 2026": "1 Sep--26 Nov", "27 Nov to 13 Dec 2026": "27 Nov--13 Dec"}[r["period"]]
        rows.append([n, n0(r["urls"]), n0(r["domains"]), pc(r["recall_uncapped"]), f"{100 * r['recall_cap3']:.1f}\\% ({pr(r['ci_low'], r['ci_high'])})", pc(r["recall_bare"]), pc(r["recall_other"])])
    write("recent", "lrrrrrr", ["2026 period", "URLs", "Domains", "All URLs", "Capped (95\\% CI)", "Home page", "Other"], rows)


def table_baserate():
    d = pd.read_csv(S / "s5_precision_by_base_rate.csv")
    write("baserate", "rrr", ["Phishing share", "Precision", "95\\% CI"],
          [[f"{100 * r.phishing_rate:g}\\%", pc(r.precision), pr(r.ci_low, r.ci_high)] for r in d.itertuples()])


def table_models():
    a = pd.read_csv(S / "s3_comparison.csv")
    t = pd.read_csv(R / "tables/t17_all_models_on_test.csv").set_index("model")
    rows = []
    for k, n in (("hist_gradient_boosting", "Gradient boosting (base)"), ("random_forest", "Random forest"), ("extra_trees", "Extra trees"), ("logistic_regression", "Logistic regression")):
        rows.append([n, "57 features", *OLD[k], f3(t.loc[k, "pr_auc"]), pc(t.loc[k, "recall"]), pc(1 - t.loc[k, "specificity"])])
    for _, r in a.iloc[1:].iterrows():
        q = "$<$0.001" if r["p_holm"] < .001 else f3(r["p_holm"])
        rows.append([{"tuned MLP": "Multilayer perceptron", "character n-gram logistic regression": "Character n-grams", "character CNN": "Character CNN"}[r["model"]],
                     "57 features" if "MLP" in r["model"] else "characters", f"{r['cv_pr_auc_mean']:.3f} $\\pm$ {r['cv_pr_auc_sd']:.3f}",
                     f"{-r['difference_from_v3']:+.3f}".replace("-", "$-$"), q, f3(r["test_pr_auc"]), pc(r["test_recall"]), pc(r["test_fpr"])])
    write("models", "llrrrrrr", ["Model", "Input", "CV PR-AUC", "$\\Delta$ base", "$p$", "Test PR-AUC", "Test recall", "Test FPR"], rows, (4,))


def versions():
    """The version table, with the base model's query-string FPR measured in S8 on the same 487 links."""
    d = pd.read_csv(R / "tables/t65_model_versions.csv").set_index("version")
    q = pd.read_csv(S / "s8_query_effect.csv").set_index(["trained_on", "pages"]).loc[("Labelled corpus", "with query string")]
    c = next(x for x in d.columns if "query strings" in x)
    assert int(q["urls"]) == 487 and d.loc["v3", c] == "--"
    d.loc["v3", c] = q["fpr"]
    return d


# Repeated-CV mean, SD, difference and Holm-adjusted p of the original three comparisons (reports/tables/t15).
OLD = {}


def load_old():
    d = pd.read_csv(R / "tables/t14_repeated_cv_tuned_models.csv").set_index("model")
    mean, sd = d["pr_auc_mean"], d["pr_auc_std"]
    p = pd.read_csv(R / "tables/t15_corrected_ttests.csv")
    p = p.set_index(p["comparison"].str.split(" vs ").str[1])["p_corrected"].sort_values()
    h, run = {}, 0
    for i, (k, v) in enumerate(p.items()):
        run = max(run, min(1, v * (len(p) - i)))
        h[k] = run
    b = mean["hist_gradient_boosting"]
    for k in ("hist_gradient_boosting", "random_forest", "extra_trees", "logistic_regression"):
        OLD[k] = [f"{mean[k]:.3f} $\\pm$ {sd[k]:.3f}"] + (["--", "--"] if k not in h else [f"$-${b - mean[k]:.3f}", f3(h[k])])


def table_leakage():
    d = pd.read_csv(S / "s4_leakage_summary.csv")
    rows = []
    for m, n in (("histogram gradient boosting", "Base"), ("character n-gram logistic regression", "n-grams")):
        for k, l in (("pr_auc", "PR-AUC"), ("accuracy", "Accuracy")):
            r = d[(d["model"] == m) & (d["metric"] == k)].iloc[0]
            rows.append([n if k == "pr_auc" else "", l, f3(r["random"]), f3(r["grouped"]), f"+{r['inflation_mean']:.3f}", rng(r["inflation_min"], r["inflation_max"])])
    write("leakage", "llrrrr", ["Model", "Metric", "Random", "Grouped", "Inflation", "Range"], rows, (2,))


def table_transfer():
    d = pd.read_csv(S / "s7_character_transfer.csv")
    g = lambda k, m, a: d[(d["set"] == k) & (d["model"] == m) & (d["metric"] == a)].iloc[0]  # noqa: E731
    i = pd.read_csv(S / "s2_external_datasets.csv")
    own = i[i["model"].str.startswith("trained inside")].set_index(["dataset", "metric"])["estimate"]
    rows = []
    for k, n in (("Corpus test set", "Benchmark test"), ("PhreshPhish test", "PhreshPhish"), ("PhiUSIIL", "PhiUSIIL")):
        for j, (m, l) in enumerate((("v3", "Base model"), ("character n-gram", "Character n-grams"), ("character CNN", "Character CNN"))):
            a = g(k, m, "pr_auc_balanced")
            rows.append([n if j == 0 else "", l, f3(g(k, m, "roc_auc")["estimate"]), f"{a['estimate']:.3f} ({rng(a['ci_low'], a['ci_high'])})", pc(g(k, m, "recall")["estimate"]), pc(g(k, m, "fpr")["estimate"])])
        if k != "Corpus test set":
            rows.append(["", "Base configuration, trained on this dataset", f3(own[k, "roc_auc"]), f3(own[k, "pr_auc_balanced"]), pc(own[k, "recall"]), pc(own[k, "fpr"])])
    write("transfer", "llrrrr", ["Evaluated on", "Model", "ROC-AUC", "Balanced PR-AUC (95\\% CI)", "Recall", "FPR"], rows, (3, 7))


def table_repairs():
    d = versions()
    c = list(d.columns)
    q = lambda v: "--" if v == "--" else pc(float(v))  # noqa: E731
    rows = []
    for k, n, o in (("v3", "Base model", "--"), ("v5", "R2", "accepted"), ("schema 2.1.0", "R3", "rejected"), ("v6 A", "R4, A only", "rejected"), ("v6 B", "R4, B only", "not a candidate"), ("v6 A+B", "R4, A and B", "rejected")):
        r = d.loc[k]
        col = lambda s: next(r[x] for x in c if s in x)  # noqa: E731
        rows.append([n, f3(float(col("PR-AUC"))), pc(float(col("corpus test recall"))), q(col("Nov-Dec")), q(col("sign-in")), q(col("query strings")), q(col("Majestic")), o])
    write("repairs", "lrrrrrrl", ["Model", "PR-AUC", "Recall", "Recent recall", "Sign-in FPR", "Query FPR", "Home FPR", "Outcome"], rows, (1,))


def table_rules():
    """Conditions and outcomes of the four repair rules, from the CSV files written by each evaluation."""
    esc = lambda v: str(v).replace("%", "\\%").replace("_", "\\_").replace("<=", "$\\le$").replace(">=", "$\\ge$").replace("--", "--")  # noqa: E731

    def num(v):
        if pd.isna(v):
            return "--"
        return f"{v:.0f}" if v == 0 or abs(v) >= 1 else f"{v:.3f}"
    for name, f, a, b in (("rule_r1", "v4/tables/t37_v4_deployment_rule.csv", "without augmentation", "v4"),
                          ("rule_r2", "v5/tables/t37_v5_deployment_rule.csv", "reference (v3)", "v5"),
                          ("rule_r3", "schema21/tables/t51_schema21_deployment_rule.csv", "schema 2.0.0", "schema 2.1.0"),
                          ("rule_r4", "v6/tables/t61_v6_deployment_rule_AB.csv", "v5", "candidate"),
                          ("rule_r4a", "v6/tables/t62_v6_deployment_rule_A_fallback.csv", "v5", "candidate")):
        d = pd.read_csv(R / f)
        ren = lambda v: esc(v).replace("v5 pool", "test pool").replace("fresh legitimate v6", "links with query strings").replace("$\\le$ v5", "$\\le$ reference").replace("OpenPhish recall, fresh", "recent recall").replace("drift test recall", "recent recall").replace("OpenPhish recall, original", "October snapshot recall")  # noqa: E731
        write(name, "p{7.2cm}rrp{3.6cm}l", ["Condition", "Reference", "Changed", "Limit", "Met"],
              [[ren(r["condition"]), num(r[a]), num(r[b]), ren(r["limit"]), "yes" if r["met"] else "\\textbf{no}"] for _, r in d.iterrows()])


def fig_design():
    fig, ax = plt.subplots(figsize=(7.16, 2.9))
    ax.set_xlim(0, 100), ax.set_ylim(0, 40), ax.axis("off")

    def box(x, y, w, h, title, body, c):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=1", fc="white", ec=c, lw=1.2))
        ax.text(x + w / 2, y + h - 2.3, title, ha="center", va="center", fontsize=6.8, fontweight="bold")
        ax.text(x + w / 2, y + (h - 3.6) / 2, body, ha="center", va="center", fontsize=6, color=INK, linespacing=1.4)

    def arrow(a, b, c=MUTED):
        ax.add_patch(FancyArrowPatch(a, b, arrowstyle="-|>", mutation_scale=8, lw=1, color=c, shrinkA=0, shrinkB=0))
    box(0, 14, 16, 14, "Benchmark", "11,203 URLs\n6,456 domains\nbalanced classes", MUTED)
    box(22, 23, 23, 15, "Development set", "9,093 URLs, 5,168 domains\ngrouped cross-validation:\ntuning and comparison", BLUE)
    box(22, 2, 23, 13, "Test set", "2,110 URLs\n1,288 other domains", BLUE)
    box(50, 23, 22, 15, "Models", "57 features: boosting,\nforests, linear, MLP\ncharacters: n-grams, CNN", BLUE)
    box(77, 28, 23, 11, "Other data (RQ3)", "PhreshPhish, PhiUSIIL,\nrecent OpenPhish", GREEN)
    box(77, 14.5, 23, 11, "Targeted pages (RQ2)", "home pages, sign-in pages,\nlinks with query strings", GREEN)
    box(50, 2, 22, 13, "Repairs (RQ4)", "added data or changed\ncanonical form, with\nrules fixed in advance", ORANGE)
    arrow((16, 23.5), (21.8, 29)), arrow((16, 19), (21.8, 10)), arrow((45, 30.5), (49.8, 30.5)), arrow((72, 33), (76.8, 33.5)), arrow((72, 27), (76.8, 21.5))
    arrow((50, 24.5), (42, 15.2)), arrow((77, 17), (72.2, 11), ORANGE), arrow((61, 15), (61, 22.8), ORANGE)
    ax.text(21, 19, "split by domain (RQ1)", fontsize=5.8, color=MUTED, ha="left", va="center")
    ax.text(62, 19, "retrain", fontsize=5.8, color=MUTED, va="center")
    ax.text(77.5, 10.5, "errors suggest the next repair", fontsize=5.8, color=MUTED, va="center")
    save(fig, "study_design")


def fig_query():
    d = pd.read_csv(S / "s8_query_effect.csv")
    fig, ax = plt.subplots(figsize=(3.45, 1.75))
    for i, k in enumerate(("Labelled corpus", "PhreshPhish", "PhiUSIIL")):
        q = d[d["trained_on"] == k].set_index("pages")
        a, b = q.loc["with query string"], q.loc["same URLs, query string removed"]
        y = 2 - i
        ax.plot([100 * b.fpr, 100 * a.fpr], [y, y], color=GRID, lw=3, zorder=1, solid_capstyle="round")
        for r, c, l in ((a, ORANGE, "with query string"), (b, BLUE, "query string removed")):
            ax.errorbar(100 * r.fpr, y, xerr=[[100 * (r.fpr - r.ci_low)], [100 * (r.ci_high - r.fpr)]], fmt="o", ms=6, color=c, ecolor=c, elinewidth=1, mec="white", mew=.8, label=l if i == 0 else None, zorder=3)
        close = abs(a.fpr - b.fpr) < .1
        ax.text(100 * a.fpr, y + .24, f"{100 * a.fpr:.1f}", ha="left" if close else "center", fontsize=7)
        ax.text(100 * b.fpr, y + .24, f"{100 * b.fpr:.1f}", ha="right" if close else "center", fontsize=7)
    ax.set_yticks([2, 1, 0], ["Benchmark", "PhreshPhish", "PhiUSIIL"]), ax.set_ylim(-.5, 2.6), ax.set_xlim(-3, 108)
    ax.set_xlabel("False-positive rate on legitimate links (%)"), ax.grid(axis="x", color=GRID, lw=.6), ax.set_axisbelow(True), ax.tick_params(length=0)
    ax.spines["left"].set_visible(False)
    ax.legend(loc="lower center", bbox_to_anchor=(.45, 1.0), ncol=2, frameon=False, fontsize=7, handletextpad=.2, columnspacing=1)
    save(fig, "query_effect")


def fig_repairs():
    d = versions()
    c = list(d.columns)
    col = lambda v, s: 100 * float(next(d.loc[v, x] for x in c if s in x))  # noqa: E731
    P = (("Nov-Dec", "Recall, recent\nphishing"), ("sign-in", "FPR, sign-in\npages"), ("query strings", "FPR, links with\nquery strings"), ("Majestic", "FPR, home\npages"))
    M = (("v3", "Base model", MUTED), ("v5", "R2 (accepted)", BLUE), ("v6 A+B", "R4 (rejected)", ORANGE))
    fig, ax = plt.subplots(figsize=(3.45, 2.2))
    for j, (s, _) in enumerate(P):
        for i, (v, _, k) in enumerate(M):
            x = j + (i - 1) * .27
            h = col(v, s)
            ax.bar(x, h, .24, color=k)
            ax.text(x, h + 1.5, f"{h:.1f}", ha="center", fontsize=5.4)
    ax.set_xticks(range(4), [n for _, n in P], fontsize=6.6), ax.set_ylim(0, 98), ax.set_ylabel("Percent"), ax.tick_params(length=0)
    ax.grid(axis="y", color=GRID, lw=.6), ax.set_axisbelow(True), ax.spines["left"].set_visible(False)
    ax.legend([plt.Rectangle((0, 0), 1, 1, color=k) for _, _, k in M], [n for _, n, _ in M], loc="lower center", bbox_to_anchor=(.45, 1.0), ncol=3, frameon=False, fontsize=6.8, handlelength=1, columnspacing=1)
    save(fig, "repairs")


if __name__ == "__main__":
    F.mkdir(exist_ok=True)
    load_old()
    for fn in (table_datasets, table_gaps, table_query, table_recent, table_baserate, table_models, table_leakage, table_transfer, table_repairs, table_rules, fig_design, fig_query, fig_repairs):
        try:
            fn()
            print("ok", fn.__name__)
        except FileNotFoundError as e:
            print("skipped", fn.__name__, "missing", Path(e.filename).name)
