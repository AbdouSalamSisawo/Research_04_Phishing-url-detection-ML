"""Shared loading, cleaning and statistics for the supplementary evaluation (see PROTOCOL.md)."""
import json
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import StratifiedGroupKFold

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from threatlens_features import feature_extractor as fx  # noqa: E402

SEED = 42
OUT = REPO / "supplementary" / "results"
NAMES = list(fx.FEATURE_NAMES)


def features(urls):
    return pd.DataFrame([fx.extract_features(u) for u in urls], columns=NAMES).astype(float)


def corpus():
    """The cleaned corpus and the study's development/test split."""
    d = pd.read_parquet(REPO / "data/processed/phishing_urls_clean.parquet")
    assert len(d) == 11203, len(d)
    X, y, g = features(d["url"]), d["label"].to_numpy(), d["domain"].to_numpy()
    dev, te = next(StratifiedGroupKFold(5, shuffle=True, random_state=SEED).split(X, y, g))
    return d["url"].to_numpy(), X, y, g, dev, te


def hgb():
    t = pd.read_csv(REPO / "reports/tables/t13_tuning_summary.csv").set_index("model")
    params = json.loads(t.loc["hist_gradient_boosting", "best_params"])
    return HistGradientBoostingClassifier(random_state=SEED, early_stopping=False, **params)


def v3(X, y, dev, te):
    m = hgb().fit(X.iloc[dev], y[dev])
    ap = average_precision_score(y[te], m.predict_proba(X.iloc[te])[:, 1])
    assert abs(ap - 0.945093) < 5e-6, ap
    return m


def v5(path):
    return joblib.load(path)


def clean(df, drop_domains, cap=3, seed=SEED):
    """Corpus cleaning, then corpus-domain removal and a per-domain, per-class cap. Returns (frame, flow)."""
    flow = [("loaded", len(df))]
    df = df[df["url"].str.len().between(1, 2048)]

    def parts(u):
        try:
            p = fx.parse_url(u)
            fx.extract_features(u)
            return fx.canonical_feature_url(u).rstrip("/"), p.registrable_domain.lower()
        except Exception:
            return None, None
    k = [parts(u) for u in df["url"]]
    df = df.assign(key=[a for a, _ in k], domain=[b for _, b in k]).dropna(subset=["key"])
    flow.append(("valid", len(df)))
    df = df[df.groupby("key")["label"].transform("nunique") == 1]
    flow.append(("no label conflict", len(df)))
    df = df.drop_duplicates("key")
    flow.append(("unique", len(df)))
    df = df[~df["domain"].isin(drop_domains)]
    flow.append(("not a corpus domain", len(df)))
    if cap:
        df = df.sample(frac=1, random_state=seed)
        df = df[df.groupby(["domain", "label"]).cumcount() < cap]
        flow.append((f"at most {cap} per domain and class", len(df)))
    return df.reset_index(drop=True), flow


def balanced_weights(y):
    y = np.asarray(y)
    return np.where(y == 1, 0.5 / (y == 1).sum(), 0.5 / (y == 0).sum())


def metrics(y, p):
    hat = p >= 0.5
    return {"roc_auc": roc_auc_score(y, p),
            "pr_auc_balanced": average_precision_score(y, p, sample_weight=balanced_weights(y)),
            "recall": hat[y == 1].mean(), "fpr": hat[y == 0].mean()}


def cluster_bootstrap(groups, fn, n=1000, seed=SEED):
    """fn(index array) -> dict. Percentile intervals over resampled domains."""
    rng = np.random.default_rng(seed)
    _, inv = np.unique(groups, return_inverse=True)
    order = np.argsort(inv, kind="stable")
    idx = np.split(order, np.cumsum(np.bincount(inv))[:-1])
    rows = [fn(np.concatenate([idx[i] for i in rng.integers(0, len(idx), len(idx))])) for _ in range(n)]
    return pd.DataFrame(rows).quantile([0.025, 0.975])
