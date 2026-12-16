"""S7: v3 and the character models on external data and targeted legitimate pages. See PROTOCOL.md."""
import json

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.pipeline import Pipeline

import run_baselines as rb
from common import OUT, SEED, balanced_weights, cluster_bootstrap, fx, v3
from evaluation_sets import load

JOBS = 7


if __name__ == "__main__":
    urls, X, y, g, dev, te = rb.urls, rb.X, rb.y, rb.g, rb.dev, rb.te
    t = pd.read_csv(OUT / "s3_tuning.csv").set_index("model")["best"].map(json.loads)
    c, n = t["character n-gram logistic regression"], t["character CNN"]
    ng = Pipeline([("t", TfidfVectorizer(analyzer="char", ngram_range=(1, c["n"]), min_df=2, sublinear_tf=True, lowercase=False)),
                   ("clf", LogisticRegression(C=c["C"], solver="liblinear", max_iter=2000))]).fit(rb.C[dev], y[dev])
    m3 = v3(X, y, dev, te)
    rb.torch.set_num_threads(JOBS)

    sets = load(JOBS)
    tests = {"Corpus test set": (urls[te], X.iloc[te], y[te], g[te])}
    for k, d in sets.items():
        tests[k] = (d["url"].to_numpy(), d[list(X.columns)].astype(float), d["label"].to_numpy(), d["domain"].to_numpy())
        print(k, len(d), d["domain"].nunique(), d["label"].mean().round(3), flush=True)

    # One network, trained once, scores all sets together.
    allc = np.array([fx.canonical_feature_url(u) for k in tests for u in tests[k][0]])
    B = np.zeros((len(allc), rb.MAXLEN), dtype=np.int64)
    for i, u in enumerate(allc):
        s = [min(ord(ch), 127) + 1 for ch in u[:rb.MAXLEN]]
        B[i, :len(s)] = s
    N0 = len(rb.B)
    rb.B = rb.torch.cat([rb.B, rb.torch.from_numpy(B)])
    rb.torch.manual_seed(SEED)
    pc = rb.cnn(dev, np.arange(N0, N0 + len(allc)), n["lr"], n["epochs"])

    def stat(yy, p):
        hat = p >= .5
        r = {}
        if (yy == 1).any():
            r["recall"] = hat[yy == 1].mean()
        if (yy == 0).any():
            r["fpr"] = hat[yy == 0].mean()
        if len(r) == 2:
            r |= {"roc_auc": roc_auc_score(yy, p), "pr_auc_balanced": average_precision_score(yy, p, sample_weight=balanced_weights(yy))}
        return r

    rows, at = [], 0
    for k, (u, Z, yy, dom) in tests.items():
        P = {"v3": m3.predict_proba(Z)[:, 1], "character n-gram": ng.predict_proba(allc[at:at + len(u)])[:, 1], "character CNN": pc[at:at + len(u)]}
        at += len(u)

        def all_stats(i):
            s = {m: stat(yy[i], p[i]) for m, p in P.items()}
            return {(m, a): v for m in s for a, v in s[m].items()} | {(m, a, "d"): v - s["v3"][a] for m in s if m != "v3" for a, v in s[m].items()}
        est, ci = all_stats(np.arange(len(yy))), cluster_bootstrap(dom, all_stats)
        ci.columns = list(est)
        for m in P:
            for a in stat(yy, P[m]):
                r = {"set": k, "urls": len(u), "domains": len(set(dom)), "model": m, "metric": a, "estimate": est[(m, a)],
                     "ci_low": ci[(m, a)].iloc[0], "ci_high": ci[(m, a)].iloc[1]}
                if m != "v3":
                    q = (m, a, "d")
                    r |= {"minus_v3": est[q], "d_low": ci[q].iloc[0], "d_high": ci[q].iloc[1]}
                rows.append(r)
        pd.DataFrame(rows).to_csv(OUT / "s7_character_transfer.csv", index=False)
    print(pd.DataFrame(rows).round(3).to_string())
