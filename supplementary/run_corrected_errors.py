"""Most confident test errors of v3 with the corrected attributions.

Replaces the contribution columns of reports/tables/t31 and t32, which were written before the attribution fix of
2026-12-16 and are kept unchanged as a record. Also prints v3's recall by hosting domain on the October snapshot.
"""
import numpy as np
import pandas as pd
from sklearn.pipeline import Pipeline

from common import NAMES, OUT, REPO, clean, corpus, features, v3
from threatlens_features.explanation_service import contributions_for_boosting

if __name__ == "__main__":
    urls, X, y, g, dev, te = corpus()
    m = v3(X, y, dev, te)
    p, rows = m.predict_proba(X.iloc[te])[:, 1], []
    defang = lambda u: u.replace("http", "hxxp", 1).replace(".", "[.]")  # noqa: E731
    for kind, idx in (("missed phishing", [i for i in np.argsort(p) if y[te][i] == 1][:10]), ("false alarm", [i for i in np.argsort(-p) if y[te][i] == 0][:10])):
        for i in idx:
            c = contributions_for_boosting(Pipeline([("clf", m)]), X.iloc[te[i]].to_numpy())[1]
            top = sorted(c.items(), key=lambda t: -abs(t[1]))[:3]
            rows.append({"error": kind, "url_defanged": defang(urls[te[i]]), "p_phishing": p[i], "largest_contributions": ", ".join(f"{a} ({b:+.2f})" for a, b in top)})
    pd.DataFrame(rows).to_csv(OUT / "s6_confident_errors_corrected.csv", index=False)
    print(pd.DataFrame(rows).to_string(max_colwidth=90))
    raw = [s.strip() for s in open(REPO / "data/raw/openphish_feed.txt", encoding="utf8") if s.strip()]
    d, _ = clean(pd.DataFrame({"url": raw, "label": 1}), set(g), cap=None)
    d["hit"] = m.predict_proba(features(d["url"])[NAMES])[:, 1] >= .5
    print(d.groupby("domain")["hit"].agg(["size", "mean"]).sort_values("size", ascending=False).head(4))
    print("all other domains", d[d["domain"] != d["domain"].mode()[0]]["hit"].mean())
