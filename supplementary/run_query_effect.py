"""S8: the same legitimate pages scored by models trained on three corpora. See PROTOCOL.md."""
import numpy as np
import pandas as pd

from common import NAMES, OUT, SEED, cluster_bootstrap, corpus, features, hgb
from evaluation_sets import load

if __name__ == "__main__":
    S = load()
    for k, d in S.items():
        print(f"{k}: {len(d)} URLs, {d['domain'].nunique()} domains, {d['label'].mean():.3f} phishing", flush=True)
    urls, X, y, g, dev, te = corpus()
    train = {"Labelled corpus": (X.iloc[dev], y[dev], set(g[dev]))}
    for k in ("PhreshPhish test", "PhiUSIIL"):
        d = S[k].iloc[np.random.default_rng(SEED).permutation(len(S[k]))[:20000]]
        train[k.replace(" test", "")] = (d[NAMES].astype(float), d["label"].to_numpy(), set(d["domain"]))
    q = S["Legitimate URLs with query strings"]
    stripped = features(q["url"].str.split("?").str[0])
    rows = []
    for k, (A, b, dom) in train.items():
        m = hgb().fit(A, b)
        flag = lambda Z: m.predict_proba(Z[NAMES])[:, 1] >= .5  # noqa: E731
        for name, Z, dd, base in (("with query string", q, q["domain"], None), ("same URLs, query string removed", stripped, q["domain"], q),
                                  ("sign-in pages", S["Sign-in pages"], S["Sign-in pages"]["domain"], None),
                                  ("home pages", S["Majestic home pages"], S["Majestic home pages"]["domain"], None)):
            keep = ~np.array(dd.isin(dom))
            h = flag(Z)[keep].astype(float)
            e = h if base is None else flag(base)[keep].astype(float) - h
            ci = cluster_bootstrap(np.array(dd)[keep], lambda i: {"f": h[i].mean(), "d": e[i].mean()}, n=2000)
            rows.append({"trained_on": k, "training_urls": len(b), "pages": name, "urls": int(keep.sum()), "domains": int(dd[keep].nunique()),
                         "fpr": h.mean(), "ci_low": ci["f"].iloc[0], "ci_high": ci["f"].iloc[1]}
                        | ({} if base is None else {"query_effect": e.mean(), "effect_low": ci["d"].iloc[0], "effect_high": ci["d"].iloc[1]}))
    pd.DataFrame(rows).to_csv(OUT / "s8_query_effect.csv", index=False)
    print(pd.DataFrame(rows).round(3).to_string())
