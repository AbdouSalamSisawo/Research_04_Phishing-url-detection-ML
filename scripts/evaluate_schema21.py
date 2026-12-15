"""Schema 2.1.0 evaluation, per docs/schema_2_1_protocol.md (ML repo).

Rebuilds the v5 evaluation model exactly as notebooks/v5_weighted_signin.ipynb does
(same cleaning, split, seed, v3 configuration, sign-in weight 0.15), trained on
schema 2.0.0 features. Then scores every evaluation set with features computed
under 2.0.0 and under 2.1.0. Schema 2.0.0 == 2.1.0 with an empty CLICK_ID_PARAMS,
so toggling that set reproduces both exactly.

Outcome: rejected (condition 2). See docs/schema_2_1_protocol.md.

usage (from the repository root):
    python scripts/evaluate_schema21.py
It reads the candidate extractor from reports/schema21/, the deployed model
from artifacts/phishing_model.joblib (v5.0.0, sha256 c9acacc379b522c1...) and
writes tables to reports/schema21/tables/.
"""
import importlib.util
import ipaddress
import json
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import average_precision_score, confusion_matrix
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import Pipeline

ML = Path(__file__).resolve().parent.parent
OUT = ML / "reports/schema21/tables"
OUT.mkdir(parents=True, exist_ok=True)
_spec = importlib.util.spec_from_file_location(
    "fx", ML / "reports/schema21/feature_extractor_2_1_0_candidate.py")
fx = importlib.util.module_from_spec(_spec)
sys.modules["fx"] = fx  # dataclasses look the module up by name
_spec.loader.exec_module(fx)

SEED, MAX_URL_LEN, W = 42, 2048, 0.15
CLICK_IDS = fx.CLICK_ID_PARAMS
assert fx.FEATURE_SCHEMA_VERSION == "2.1.0"


def schema(version):
    fx.CLICK_ID_PARAMS = CLICK_IDS if version == "2.1.0" else frozenset()


def features_of(urls):
    return pd.DataFrame([fx.extract_features(u) for u in urls], columns=list(fx.FEATURE_NAMES)).astype(float)


def parses(u):
    try:
        fx.parse_url(u)
        return True
    except fx.URLValidationError:
        return False


def domain_group(url):
    p = fx.parse_url(url)
    host = (p.hostname or "").lower().strip("[]")
    try:
        ipaddress.ip_address(host)
        return host
    except ValueError:
        return p.registrable_domain.lower()


def wilson(k, n, z=1.96):
    p = k / n
    c = (p + z * z / (2 * n)) / (1 + z * z / n)
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return c - h, c + h


# --- corpus cleaning (notebook cell 9) ---------------------------------------
# Cleaning, de-duplication and grouping do not depend on the canonical form's
# query handling (normalise_url_for_dedup is separate), but run them under 2.0.0.
schema("2.0.0")
raw = pd.concat([pd.read_parquet(ML / "data/raw" / f, columns=["url", "status"]).assign(hf_split=f.split(".")[0])
                 for f in ("train.parquet", "test.parquet")], ignore_index=True)
raw["label"] = raw["status"].astype(str).str.strip().str.lower().map({"phishing": 1, "legitimate": 0})
data = raw.dropna(subset=["label"]).copy()
data["label"] = data["label"].astype(int)
data["url"] = data["url"].astype(str).str.strip()
data = data[data["url"].str.len() > 0]
data = data[data["url"].str.len() <= MAX_URL_LEN]
data = data[data["url"].map(parses)]
data["canonical"] = data["url"].map(fx.normalise_url_for_dedup)
lab = data.groupby("canonical")["label"].nunique()
data = data[~data["canonical"].isin(set(lab[lab > 1].index))]
data = data.drop_duplicates("canonical", keep="first").reset_index(drop=True)
data["domain"] = data["url"].map(domain_group)
assert len(data) == 11203, len(data)

# --- sign-in augmentation and pool (cell 12) ---------------------------------
corpus_domains, corpus_canon = set(data["domain"]), set(data["canonical"])


def clean_aug(frame):
    f = frame.copy()
    f["url"] = f["url"].astype(str).str.strip()
    f = f[(f["url"].str.len() > 0) & (f["url"].str.len() <= MAX_URL_LEN) & f["url"].map(parses)]
    f["canonical"] = f["url"].map(fx.normalise_url_for_dedup)
    f = f[~f["canonical"].isin(corpus_canon)].drop_duplicates("canonical")
    f["domain"] = f["url"].map(domain_group)
    return f[~f["domain"].isin(corpus_domains)]


aug_train = clean_aug(pd.read_csv(ML / "data/augmentation/legit_signin_urls.csv")).reset_index(drop=True)
signin_eval = clean_aug(pd.read_csv(ML / "data/augmentation/v5_eval_signin_urls.csv"))
signin_eval = signin_eval[~signin_eval["domain"].isin(set(aug_train["domain"]))].reset_index(drop=True)
data["source"] = "corpus"
data = pd.concat([data, pd.DataFrame({"url": aug_train["url"], "label": 0, "domain": aug_train["domain"],
                                      "source": "signin_augmentation"})], ignore_index=True)

# --- split (cell 15) -----------------------------------------------------------
y, groups, urls = data["label"].to_numpy(), data["domain"].to_numpy(), data["url"].to_numpy()
X20 = features_of(urls)
is_aug = (data["source"] == "signin_augmentation").to_numpy()
corp, aug = np.where(~is_aug)[0], np.where(is_aug)[0]
c_dev, c_test = next(StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=SEED)
                     .split(X20.iloc[corp], y[corp], groups[corp]))
dev_idx, test_idx = np.concatenate([corp[c_dev], aug]), corp[c_test]
assert set(groups[dev_idx]).isdisjoint(set(groups[test_idx]))

best = json.loads(pd.read_csv(ML / "reports/tables/t13_tuning_summary.csv")
                  .set_index("model").loc["hist_gradient_boosting", "best_params"])
config = Pipeline([("clf", HistGradientBoostingClassifier(random_state=SEED, early_stopping=False))]).set_params(
    **{f"clf__{k}": v for k, v in best.items()})
model = clone(config).fit(X20.iloc[dev_idx], y[dev_idx],
                          clf__sample_weight=np.where(is_aug[dev_idx], W, 1.0))
y_test, urls_test = y[test_idx], urls[test_idx]

# --- evaluation sets (cell 22) -------------------------------------------------
def frame_probes(lines):
    keep = [u for u in dict.fromkeys(l.strip() for l in lines if l.strip().startswith("http"))
            if parses(u) and len(u) <= MAX_URL_LEN]
    return list(keep)


op_old = frame_probes((ML / "data/raw/openphish_feed.txt").read_text(encoding="utf-8").splitlines())
op_new = frame_probes((ML / "data/raw/openphish_fresh_v5.txt").read_text(encoding="utf-8").splitlines())
maj = pd.read_csv(ML / "data/raw/majestic_million.csv", usecols=["GlobalRank", "Domain"], nrows=1000)
mj = frame_probes([f"https://{d.strip().lower()}" for d in maj["Domain"].astype(str) if "." in d])
mj = [u for u in mj if domain_group(u) not in set(data["domain"])]
sets = {"corpus test": list(urls_test), "v5 sign-in pool": list(signin_eval["url"]),
        "OpenPhish, original": op_old, "OpenPhish, fresh": op_new, "Majestic top 1,000 (not in training)": mj}

scores = {}
for version in ("2.0.0", "2.1.0"):
    schema(version)
    scores[version] = {name: model.predict_proba(features_of(u))[:, 1] for name, u in sets.items()}


def summary(version):
    s = scores[version]
    p = s["corpus test"]
    tn, fp, fn, tp = confusion_matrix(y_test, (p >= 0.5).astype(int), labels=[0, 1]).ravel()
    out = {"corpus test PR-AUC": average_precision_score(y_test, p), "corpus test recall": tp / (tp + fn),
           "corpus test precision": tp / (tp + fp), "corpus test FPR": fp / (fp + tn)}
    for name, metric in [("v5 sign-in pool", "FPR"), ("OpenPhish, original", "recall"),
                         ("OpenPhish, fresh", "recall"), ("Majestic top 1,000 (not in training)", "FPR")]:
        k, n = int((s[name] >= 0.5).sum()), len(s[name])
        lo, hi = wilson(k, n)
        out[f"{name} {metric}"] = k / n
        out[f"{name} {metric} 95% CI"] = f"[{lo:.3f}, {hi:.3f}] (n={n})"
    return out


old, new = summary("2.0.0"), summary("2.1.0")

# Gate: the rebuilt model under 2.0.0 must reproduce v5's committed t37 values.
t37 = pd.read_csv(ML / "reports/v5/tables/t37_v5_deployment_rule.csv").set_index("condition")["v5"]
gate = {
    "corpus test PR-AUC": (old["corpus test PR-AUC"], t37["2. corpus test PR-AUC"]),
    "corpus test recall": (old["corpus test recall"], t37["3. corpus test recall"]),
    "OpenPhish, original recall": (old["OpenPhish, original recall"], t37["4. OpenPhish recall, original"]),
    "OpenPhish, fresh recall": (old["OpenPhish, fresh recall"], t37["5. OpenPhish recall, fresh"]),
    "v5 sign-in pool FPR": (old["v5 sign-in pool FPR"], t37["1. sign-in FPR, v5 pool"]),
}
gate_ok = all(abs(a - b) < 1e-9 for a, b in gate.values())
print("GATE (rebuilt model reproduces committed v5 results):", gate_ok)
for k, (a, b) in gate.items():
    print(f"   {k:32s} rebuilt {a:.6f}  committed {b:.6f}")
if not gate_ok:
    sys.exit("Gate failed: the run stops, as the protocol requires.")

# Tracking probe with the DEPLOYED model (served under 2.1.0).
deployed = joblib.load(ML / "artifacts/phishing_model.joblib")
PAGES = [
    "https://www.ikea.com/my/en/p/billy-bookcase-white-00263850/",
    "https://www.amazon.com/dp/B0BSHF7WHW",
    "https://www.bbc.com/news/technology",
    "https://www.etsy.com/listing/1234567890/handmade-ceramic-mug",
    "https://github.com/pallets/flask",
    "https://www.nike.com/t/air-force-1-07-mens-shoes-jBrhbr",
    "https://www.booking.com/hotel/my/the-majestic.html",
    "https://elements.envato.com/web-templates/cybersecurity",
]
TRACK = {
    "srsltid": "srsltid=AfmBOoqWQ3nPq_Kx7Zt9-8jYc2LmR4vH1sUeT6bN0aDgFwXyIpE",
    "gclid": "gclid=Cj0KCQiA4NWrBhD-ARIsAFCKwWt8n3Z7xYpQm2vL9kR_4sJdHf6aGcBEALw_wcB",
    "fbclid": "fbclid=IwAR2xK7mPq9Lz4bN8vYc1dRf6hTgJw3sUeA0kXiOo5nQpMlWbZyCtVuDe",
}
probe_rows = []
for version in ("2.0.0", "2.1.0"):
    schema(version)
    for page in PAGES:
        base = deployed.predict_proba(features_of([page]))[0, 1]
        for name, q in TRACK.items():
            u = page + ("&" if "?" in page else "?") + q
            p = deployed.predict_proba(features_of([u]))[0, 1]
            probe_rows.append({"schema": version, "page": page, "parameter": name,
                               "score_without": round(base * 100), "score_with": round(p * 100),
                               "flagged": bool(p >= 0.5), "identical": bool(abs(p - base) < 1e-12)})
probe = pd.DataFrame(probe_rows)
probe.to_csv(OUT / "t50_tracking_probe.csv", index=False)
p21 = probe[probe.schema == "2.1.0"]

rows = [
    ("1. tracking probe flagged (of 24)", int(probe[probe.schema == "2.0.0"].flagged.sum()), int(p21.flagged.sum()),
     "0 of 24, each identical to its page", p21.flagged.sum() == 0 and p21.identical.all()),
    ("2. corpus test recall", old["corpus test recall"], new["corpus test recall"], ">= 0",
     new["corpus test recall"] - old["corpus test recall"] >= 0),
    ("3. corpus test PR-AUC", old["corpus test PR-AUC"], new["corpus test PR-AUC"], ">= -0.005",
     new["corpus test PR-AUC"] - old["corpus test PR-AUC"] >= -0.005),
    ("4a. OpenPhish recall, original", old["OpenPhish, original recall"], new["OpenPhish, original recall"], ">= 0",
     new["OpenPhish, original recall"] - old["OpenPhish, original recall"] >= 0),
    ("4b. OpenPhish recall, fresh", old["OpenPhish, fresh recall"], new["OpenPhish, fresh recall"], ">= 0",
     new["OpenPhish, fresh recall"] - old["OpenPhish, fresh recall"] >= 0),
    ("5. sign-in FPR, v5 pool", old["v5 sign-in pool FPR"], new["v5 sign-in pool FPR"], "<= 0",
     new["v5 sign-in pool FPR"] - old["v5 sign-in pool FPR"] <= 0),
]
rule = pd.DataFrame(rows, columns=["condition", "schema 2.0.0", "schema 2.1.0", "limit", "met"])
rule["change"] = rule["schema 2.1.0"] - rule["schema 2.0.0"]
rule.to_csv(OUT / "t51_schema21_deployment_rule.csv", index=False)
detail = pd.DataFrame({"schema 2.0.0": old, "schema 2.1.0": new})
detail.to_csv(OUT / "t52_schema21_all_metrics.csv")

changed = {name: int((scores["2.0.0"][name] != scores["2.1.0"][name]).sum()) for name in sets}
pd.DataFrame([{"set": k, "urls": len(sets[k]), "urls whose score changed": v} for k, v in changed.items()]) \
    .to_csv(OUT / "t53_schema21_urls_affected.csv", index=False)

pd.set_option("display.width", 200)
print(rule.to_string(index=False))
print(detail.to_string())
print("URLs whose score changed:", changed)
print("SCHEMA 2.1.0 ACCEPTED:", bool(rule["met"].all()))

# Every URL whose score changed (diagnostic, added after the result was known).
moved = []
for name in sets:
    a, b = scores["2.0.0"][name], scores["2.1.0"][name]
    for i in np.where(a != b)[0]:
        moved.append({"set": name, "label": int(y_test[i]) if name == "corpus test" else ("phishing" if "OpenPhish" in name else ""),
                      "score 2.0.0": round(a[i] * 100, 1), "score 2.1.0": round(b[i] * 100, 1),
                      "url (defanged)": sets[name][i].replace("http", "hxxp", 1).replace(".", "[.]", 1)})
pd.DataFrame(moved).to_csv(OUT / "t54_schema21_changed_urls.csv", index=False)
print(pd.DataFrame(moved).to_string(index=False))
