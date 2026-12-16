"""S1 (recent phishing), S2 (external datasets), S5 (base rates), S6 (attributions). See PROTOCOL.md.

Usage: python supplementary/run_transfer.py <path to the deployed phishing_model.joblib>
"""
import hashlib
import sys

import numpy as np
import pandas as pd
import shap
from scipy.stats import spearmanr
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import Pipeline

from common import (NAMES, OUT, REPO, SEED, balanced_weights, clean, cluster_bootstrap, corpus, features, fx, hgb,
                    metrics, v3, v5)
from threatlens_features.explanation_service import contributions_for_boosting

RAW = REPO / "data" / "raw"
urls, X, y, g, dev, te = corpus()
m3 = v3(X, y, dev, te)
models = {"v3": m3, "v5": v5(sys.argv[1])}
corpus_domains = set(g)
save = lambda rows, name: pd.DataFrame(rows).to_csv(OUT / f"{name}.csv", index=False)  # noqa: E731
pd.DataFrame([{"file": f.name, "sha256": hashlib.sha256(f.read_bytes()).hexdigest()} for f in
              (RAW / "phreshphish_test_urls.parquet", RAW / "phiusiil_urls.parquet")]
             ).to_csv(OUT / "s0_external_checksums.csv", index=False)

# ---------------------------------------------------------------- S1
rows, flows = [], []
for period, f in (("29 Oct 2026 snapshot", "openphish_feed.txt"), ("1 Sep to 26 Nov 2026", "openphish_train_v6.txt"),
                  ("27 Nov to 13 Dec 2026", "openphish_fresh_v5.txt")):
    raw = [s.strip() for s in open(RAW / f, encoding="utf8") if s.strip()]
    d, flow = clean(pd.DataFrame({"url": raw, "label": 1}), corpus_domains, cap=None)
    flows += [{"set": period, "step": a, "urls": b} for a, b in flow]
    Z, dom = features(d["url"]), d["domain"].to_numpy()
    bare = (Z["is_root_path"] == 1).to_numpy()
    for name, m in models.items():
        hit = (m.predict_proba(Z)[:, 1] >= 0.5).astype(float)
        s = pd.Series(hit).groupby(dom).agg(["sum", "count"])
        # Expected recall under a random cap of 3 per domain: each domain contributes min(n, 3) URLs.
        w = np.minimum(s["count"], 3)
        rng, draws = np.random.default_rng(SEED), []
        for _ in range(200):
            o = rng.permutation(len(d))
            keep = o[pd.Series(dom[o]).groupby(dom[o]).cumcount().to_numpy() < 3]
            draws.append(hit[keep].mean())
        rate, weight = (s["sum"] / s["count"]).to_numpy(), w.to_numpy()
        b = [np.average(rate[i], weights=weight[i]) for i in
             (rng.integers(0, len(s), len(s)) for _ in range(2000))]
        rows.append({"period": period, "model": name, "urls": len(d), "domains": len(s), "urls_after_cap": int(w.sum()),
                     "largest_domain_urls": int(s["count"].max()), "bare_home_page_share": bare.mean(),
                     "recall_uncapped": hit.mean(), "recall_cap3": np.mean(draws),
                     "ci_low": np.quantile(b, .025), "ci_high": np.quantile(b, .975),
                     "recall_per_domain_mean": rate.mean(),
                     "recall_bare": hit[bare].mean(), "recall_other": hit[~bare].mean()})
save(rows, "s1_recent_phishing_recall")
print(pd.DataFrame(rows).round(3).to_string(), flush=True)

# ---------------------------------------------------------------- S2
pp = pd.read_parquet(RAW / "phreshphish_test_urls.parquet")
pp["label"] = (pp["label"] == "phish").astype(int)
pu = pd.read_parquet(RAW / "phiusiil_urls.parquet")
pu["label"] = 1 - pu["label"]                     # PhiUSIIL codes legitimate as 1
res, fmt, years = [], [], []


def format_shares(name, u, Z, lab):
    www = np.array([fx.parse_url(a).hostname.startswith("www.") for a in u])
    best = max(((max(a, 1 - a), n) for n in NAMES if Z[n].nunique() > 1 for a in [roc_auc_score(lab, Z[n])]))
    for c, cn in ((0, "legitimate"), (1, "phishing")):
        k = lab == c
        fmt.append({"dataset": name, "class": cn, "urls": int(k.sum()), "bare_home_page": Z["is_root_path"][k].mean(),
                    "www": www[k].mean(), "https": Z["is_https"][k].mean(),
                    "query_string": (Z["nb_query_params"][k] > 0).mean(), "best_single_feature": best[1],
                    "best_single_feature_auc": best[0]})


format_shares("labelled corpus (this study)", urls, X, y)
p = m3.predict_proba(X.iloc[te])[:, 1]
ci = cluster_bootstrap(g[te], lambda i: metrics(y[te][i], p[i]))
for k, v in metrics(y[te], p).items():
    res.append({"dataset": "corpus test set", "model": "v3", "metric": k, "estimate": v,
                "ci_low": ci[k].iloc[0], "ci_high": ci[k].iloc[1]})
for name, d in (("PhreshPhish test", pp), ("PhiUSIIL", pu)):
    d, flow = clean(d, corpus_domains)
    flows += [{"set": name, "step": a, "urls": b} for a, b in flow]
    Z, lab, dom = features(d["url"]), d["label"].to_numpy(), d["domain"].to_numpy()
    flows += [{"set": name, "step": f"final: {c} (domains {d.loc[lab == i, 'domain'].nunique()})", "urls": int((lab == i).sum())}
              for i, c in ((0, "legitimate"), (1, "phishing"))]
    format_shares(name, d["url"], Z, lab)
    for mn, m in models.items():
        p = m.predict_proba(Z)[:, 1]
        ci = cluster_bootstrap(dom, lambda i: metrics(lab[i], p[i]))
        for k, v in metrics(lab, p).items():
            res.append({"dataset": name, "model": mn, "metric": k, "estimate": v,
                        "ci_low": ci[k].iloc[0], "ci_high": ci[k].iloc[1]})
        bare = (Z["is_root_path"] == 1).to_numpy()
        for seg, k in (("bare home page", bare), ("other", ~bare)):
            years.append({"dataset": name, "model": mn, "segment": seg, "phishing": int(lab[k].sum()),
                          "legitimate": int((lab[k] == 0).sum()), "recall": (p[k & (lab == 1)] >= .5).mean(),
                          "fpr": (p[k & (lab == 0)] >= .5).mean() if (k & (lab == 0)).any() else np.nan})
        if "date" in d:
            q = pd.to_datetime(d["date"]).dt.to_period("Q").astype(str).to_numpy()
            for a in np.unique(q):
                k = q == a
                years.append({"dataset": name, "model": mn, "segment": a, "phishing": int(lab[k].sum()),
                              "legitimate": int((lab[k] == 0).sum()),
                              "recall": (p[k & (lab == 1)] >= .5).mean() if lab[k].any() else np.nan,
                              "fpr": (p[k & (lab == 0)] >= .5).mean() if (lab[k] == 0).any() else np.nan})
    s = np.random.default_rng(SEED).permutation(len(d))[:20000]
    Zs, ls, ds = Z.iloc[s].reset_index(drop=True), lab[s], dom[s]
    f = []
    for a, b in StratifiedGroupKFold(5, shuffle=True, random_state=SEED).split(Zs, ls, ds):
        f.append(metrics(ls[b], hgb().fit(Zs.iloc[a], ls[a]).predict_proba(Zs.iloc[b])[:, 1]))
    for k, v in pd.DataFrame(f).mean().items():
        res.append({"dataset": name, "model": "trained inside this dataset (grouped 5-fold)", "metric": k, "estimate": v})
    back = hgb().fit(Zs, ls).predict_proba(X.iloc[te])[:, 1]
    for k, v in metrics(y[te], back).items():
        res.append({"dataset": f"corpus test set, trained on {name}", "model": "reverse transfer", "metric": k, "estimate": v})
save(res, "s2_external_datasets")
save(fmt, "s2_format_shares")
save(years, "s2_segments")
save(flows, "s0_sampling_flow")
for t in (flows, fmt, years):
    print(pd.DataFrame(t).round(3).to_string(), flush=True)
print(pd.DataFrame(res).pivot_table(index=["dataset", "model"], columns="metric", values="estimate").round(3).to_string())
print(pd.DataFrame(res).round(3).to_string(), flush=True)

# ---------------------------------------------------------------- S5
p = m3.predict_proba(X.iloc[te])[:, 1]


def prec(i, b):
    a, q = y[te][i], p[i] >= .5
    r, f = q[a == 1].mean(), q[a == 0].mean()
    return r * b / (r * b + f * (1 - b))


rates, allr = (.5, .1, .01, .001), np.arange(len(te))
ci = cluster_bootstrap(g[te], lambda i: {b: prec(i, b) for b in rates}, n=2000)
save([{"phishing_rate": b, "precision": prec(allr, b), "ci_low": ci[b].iloc[0], "ci_high": ci[b].iloc[1]} for b in rates],
     "s5_precision_by_base_rate")
print(pd.read_csv(OUT / "s5_precision_by_base_rate.csv").round(4).to_string(), flush=True)

# ---------------------------------------------------------------- S6
Xt, pipe = X.iloc[te], Pipeline([("clf", m3)])
P = np.zeros((len(te), len(NAMES)))
for i in range(len(te)):
    bias, c = contributions_for_boosting(pipe, Xt.iloc[i].to_numpy())
    P[i] = [c.get(n, 0.0) for n in NAMES]
e = shap.TreeExplainer(m3)
T = e.shap_values(Xt, check_additivity=False)
A = e.shap_values(Xt, approximate=True, check_additivity=False)
raw = m3.decision_function(Xt)
top = lambda M, k: np.argsort(-np.abs(M), axis=1)[:, :k]  # noqa: E731
t3p, t3t = top(P, 3), top(T, 3)
save([{"test_urls": len(te), "max_difference_from_shap_path_method": np.abs(P - A).max(),
       "max_additivity_error": np.abs(bias + P.sum(1) - raw).max(), "bias": bias,
       "treeshap_base_value": float(np.ravel(e.expected_value)[0]),
       "top1_agreement": (top(P, 1) == top(T, 1)).mean(),
       "top3_overlap": np.mean([len(set(a) & set(b)) / 3 for a, b in zip(t3p, t3t)]),
       "sign_agreement_top3": np.mean([np.mean(np.sign(P[i, t3p[i]]) == np.sign(T[i, t3p[i]])) for i in range(len(te))]),
       "mean_spearman_abs": np.mean([spearmanr(np.abs(P[i]), np.abs(T[i])).statistic for i in range(len(te))]),
       "mean_abs_difference": np.abs(P - T).mean()}], "s6_attribution_agreement")
print(pd.read_csv(OUT / "s6_attribution_agreement.csv").T.to_string())
