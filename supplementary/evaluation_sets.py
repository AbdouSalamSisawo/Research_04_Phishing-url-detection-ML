"""Evaluation sets shared by S7 and S8, cleaned as in common.clean and cached with their features.

The cache is data/processed/supplementary_sets.parquet (git-ignored; delete it to rebuild).
"""
import numpy as np
import pandas as pd
from joblib import Parallel, delayed

from common import NAMES, REPO, SEED, corpus, fx

RAW, AUG, CACHE = REPO / "data/raw", REPO / "data/augmentation", REPO / "data/processed/supplementary_sets.parquet"


def parts(us):
    out = []
    for u in us:
        try:
            p = fx.parse_url(u)
            f = fx.extract_features(u)
            out.append([fx.canonical_feature_url(u).rstrip("/"), p.registrable_domain.lower()] + [float(f[n]) for n in NAMES])
        except Exception:
            out.append([None] * (2 + len(NAMES)))
    return out


def clean(df, drop, cap=3, jobs=4):
    """Same steps, order and seed as common.clean, in parallel and keeping the features."""
    df = df[df["url"].str.len().between(1, 2048)].reset_index(drop=True)
    r = Parallel(n_jobs=jobs)(delayed(parts)(list(c)) for c in np.array_split(df["url"].to_numpy(), 8 * jobs))
    df = pd.concat([df, pd.DataFrame([x for c in r for x in c], columns=["key", "domain"] + NAMES)], axis=1).dropna(subset=["key"])
    df = df[df.groupby("key")["label"].transform("nunique") == 1].drop_duplicates("key")
    df = df[~df["domain"].isin(drop)]
    if cap:
        df = df.sample(frac=1, random_state=SEED)
        df = df[df.groupby(["domain", "label"]).cumcount() < cap]
    return df.reset_index(drop=True)


def load(jobs=4):
    if CACHE.exists():
        return dict(list(pd.read_parquet(CACHE).groupby("set", sort=False)))
    dom = set(corpus()[3])
    txt = lambda f: pd.DataFrame({"url": [s.strip() for s in open(RAW / f, encoding="utf8") if s.strip()], "label": 1})  # noqa: E731
    leg = lambda f: pd.read_csv(AUG / f)[["url"]].assign(label=0)  # noqa: E731
    pp = pd.read_parquet(RAW / "phreshphish_test_urls.parquet")[["url", "label"]]
    pu = pd.read_parquet(RAW / "phiusiil_urls.parquet")[["url", "label"]]
    mj = pd.read_csv(RAW / "majestic_million.csv", nrows=1000)
    signin_train = set(clean(leg("legit_signin_urls.csv"), dom, None, jobs)["domain"])
    s = {
        "PhreshPhish test": clean(pp.assign(label=(pp["label"] == "phish").astype(int)), dom, 3, jobs),
        "PhiUSIIL": clean(pu.assign(label=1 - pu["label"]), dom, 3, jobs),
        "OpenPhish, 29 Oct 2026": clean(txt("openphish_feed.txt"), dom, 3, jobs),
        "OpenPhish, 1 Sep to 26 Nov 2026": clean(txt("openphish_train_v6.txt"), dom, 3, jobs),
        "OpenPhish, 27 Nov to 13 Dec 2026": clean(txt("openphish_fresh_v5.txt"), dom, 3, jobs),
        "Sign-in pages": clean(leg("v5_eval_signin_urls.csv"), dom | signin_train, None, jobs),
        "Legitimate URLs with query strings": clean(leg("fresh_legit_eval_v6.csv"), dom, None, jobs),
        "Majestic home pages": clean(pd.DataFrame({"url": "https://" + mj["Domain"].astype(str), "label": 0}), dom, None, jobs),
    }
    q = s["Legitimate URLs with query strings"]
    s["Legitimate URLs with query strings"] = q[q["url"].str.contains("?", regex=False)].reset_index(drop=True)
    pd.concat([d.assign(set=k) for k, d in s.items()]).to_parquet(CACHE)
    return dict(list(pd.read_parquet(CACHE).groupby("set", sort=False)))
