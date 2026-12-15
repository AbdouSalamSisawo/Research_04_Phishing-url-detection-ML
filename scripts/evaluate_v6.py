"""Model v6 evaluation, per docs/v6_plan.md (fixed 2026-12-15, commit 5622f81).

1. Rebuilds the v5 evaluation model exactly as scripts/evaluate_schema21.py does (same cleaning,
   split, seed, v3 configuration, sign-in weight 0.15). Gate: it must reproduce v5's committed t37.
2. Trains three arms on the same development rows, with v3's configuration and no search:
     A   click-code augmentation only
     B   recent data only (OpenPhish 1 Sep-26 Nov 2026 + CC-MAIN-2026-39 legitimate, weight 1)
     A+B both (the candidate)
3. Scores every evaluation set and applies the deployment rule to A+B, then (only if A+B fails)
   to A alone, as the fallback the plan declares.

usage (from the repository root):
    python scripts/evaluate_v6.py
Inputs: data/raw/{train,test}.parquet, openphish_feed.txt, openphish_fresh_v5.txt (drift test),
openphish_train_v6.txt; data/augmentation/{legit_signin_urls, v5_eval_signin_urls,
recent_legit_train_v6, fresh_legit_eval_v6}.csv. Writes reports/v6/tables/t60-t64.
"""
import ipaddress
import json
import string
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import average_precision_score, brier_score_loss, confusion_matrix
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import Pipeline

ML = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ML))
from threatlens_features import feature_extractor as fx  # noqa: E402

OUT = ML / "reports/v6/tables"
OUT.mkdir(parents=True, exist_ok=True)
SEED, EVAL_SEED, MAX_URL_LEN, W_SIGNIN, A_SHARE = 42, 2026, 2048, 0.15, 0.15
assert fx.FEATURE_SCHEMA_VERSION == "2.0.0"


# --- helpers ----------------------------------------------------------------------------------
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


B64 = string.ascii_letters + string.digits + "-_"
HEX = "0123456789abcdef"


def click_value(name, rng):
    """A synthetic value in the platform's typical shape. Not a real identifier."""
    r = lambda alphabet, n: "".join(rng.choice(list(alphabet), n))  # noqa: E731
    return {
        "srsltid": lambda: "AfmBOo" + r(B64, 66),
        "gclid": lambda: "Cj0KCQ" + r(B64, 78) + "_wcB",
        "fbclid": lambda: "IwAR" + r(B64, 58),
        "msclkid": lambda: r(HEX, 32),
        "ttclid": lambda: "E_C_P_" + r(B64, 60),
    }[name]()


def with_code(url, name, value):
    head, hash_sign, frag = url.partition("#")
    if "?" not in head:
        sep = "?"
    elif head.endswith(("?", "&")):
        sep = ""
    else:
        sep = "&"
    return f"{head}{sep}{name}={value}{hash_sign}{frag}"


# --- corpus cleaning (identical to evaluate_schema21.py / notebook cell 9) ----------------------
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

# --- split (identical) ----------------------------------------------------------------------------
y, groups, urls = data["label"].to_numpy(), data["domain"].to_numpy(), data["url"].to_numpy()
X = features_of(urls)
is_aug = (data["source"] == "signin_augmentation").to_numpy()
corp, aug = np.where(~is_aug)[0], np.where(is_aug)[0]
c_dev, c_test = next(StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=SEED)
                     .split(X.iloc[corp], y[corp], groups[corp]))
dev_idx, test_idx = np.concatenate([corp[c_dev], aug]), corp[c_test]
assert set(groups[dev_idx]).isdisjoint(set(groups[test_idx]))

best = json.loads(pd.read_csv(ML / "reports/tables/t13_tuning_summary.csv")
                  .set_index("model").loc["hist_gradient_boosting", "best_params"])
config = Pipeline([("clf", HistGradientBoostingClassifier(random_state=SEED, early_stopping=False))]).set_params(
    **{f"clf__{k}": v for k, v in best.items()})
y_test, urls_test = y[test_idx], urls[test_idx]

# --- B: recent data -------------------------------------------------------------------------------
def probes(lines):
    return [u for u in dict.fromkeys(l.strip() for l in lines if l.strip().startswith("http"))
            if parses(u) and len(u) <= MAX_URL_LEN]


test_domains = set(groups[test_idx])
b_phish = clean_aug(pd.DataFrame({"url": probes(
    (ML / "data/raw/openphish_train_v6.txt").read_text(encoding="utf-8").splitlines())}))
b_legit = clean_aug(pd.read_csv(ML / "data/augmentation/recent_legit_train_v6.csv"))
B = pd.concat([b_phish.assign(label=1), b_legit.assign(label=0)], ignore_index=True)
B = B[~B["domain"].isin(test_domains)].drop_duplicates("canonical").reset_index(drop=True)
print(f"B: {int((B.label == 1).sum())} phishing, {int((B.label == 0).sum())} legitimate")

# --- evaluation sets ----------------------------------------------------------------------------
op_old = probes((ML / "data/raw/openphish_feed.txt").read_text(encoding="utf-8").splitlines())
drift = probes((ML / "data/raw/openphish_fresh_v5.txt").read_text(encoding="utf-8").splitlines())
fresh_legit = clean_aug(pd.read_csv(ML / "data/augmentation/fresh_legit_eval_v6.csv"))
fresh_legit = list(fresh_legit[fresh_legit["url"].map(lambda u: bool(fx.parse_url(u).query))]["url"])
if len(fresh_legit) < 300:
    sys.exit(f"Fresh legitimate v6 has {len(fresh_legit)} URLs (< 300): the run stops, as the plan requires.")
maj = pd.read_csv(ML / "data/raw/majestic_million.csv", usecols=["GlobalRank", "Domain"], nrows=1000)
mj = probes([f"https://{d.strip().lower()}" for d in maj["Domain"].astype(str) if "." in d])
mj = [u for u in mj if domain_group(u) not in set(data["domain"])]
SETS = {"corpus test": list(urls_test), "v5 sign-in pool": list(signin_eval["url"]),
        "OpenPhish, original": op_old, "drift test (v5 fresh OpenPhish)": drift,
        "fresh legitimate v6": fresh_legit, "Majestic top 1,000 (not in training)": mj}
FEATS = {k: features_of(v) for k, v in SETS.items()}

# Tracking probe: the 24 fixed URLs of docs/schema_2_1_protocol.md.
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
    "srsltid": "AfmBOoqWQ3nPq_Kx7Zt9-8jYc2LmR4vH1sUeT6bN0aDgFwXyIpE",
    "gclid": "Cj0KCQiA4NWrBhD-ARIsAFCKwWt8n3Z7xYpQm2vL9kR_4sJdHf6aGcBEALw_wcB",
    "fbclid": "IwAR2xK7mPq9Lz4bN8vYc1dRf6hTgJw3sUeA0kXiOo5nQpMlWbZyCtVuDe",
}
probe_urls = [(page, name, with_code(page, name, v)) for page in PAGES for name, v in TRACK.items()]
probe_X = features_of([u for _, _, u in probe_urls])

# Invariance pairs: each URL with each of 3 codes (evaluation seed, not the training seed).
erng = np.random.default_rng(EVAL_SEED)
EVAL_CODES = ("srsltid", "gclid", "fbclid")
inv_legit = list(SETS["fresh legitimate v6"]) + list(SETS["v5 sign-in pool"])
inv = {"legit": inv_legit, "phish": list(SETS["drift test (v5 fresh OpenPhish)"])}
INV_X = {k: [features_of([with_code(u, c, click_value(c, erng)) for u in v]) for c in EVAL_CODES]
         for k, v in inv.items()}
INV_BASE = {"legit": pd.concat([FEATS["fresh legitimate v6"], FEATS["v5 sign-in pool"]], ignore_index=True),
            "phish": FEATS["drift test (v5 fresh OpenPhish)"]}


# --- arms -----------------------------------------------------------------------------------------
def training_rows(use_a, use_b):
    """(features, labels, weights) for an arm. Corpus dev + sign-in rows always; B and A optional."""
    tr_urls = list(urls[dev_idx])
    tr_y = list(y[dev_idx])
    tr_w = list(np.where(is_aug[dev_idx], W_SIGNIN, 1.0))
    if use_b:
        tr_urls += list(B["url"])
        tr_y += list(B["label"])
        tr_w += [1.0] * len(B)
    tr_y, tr_w = np.array(tr_y), np.array(tr_w)
    if use_a:
        rng = np.random.default_rng(SEED)
        add_u, add_y, add_w = [], [], []
        for cls in (0, 1):
            idx = np.where(tr_y == cls)[0]
            pick = rng.choice(idx, size=int(round(A_SHARE * len(idx))), replace=False)
            for i in sorted(pick):
                name = ("srsltid", "gclid", "fbclid", "msclkid", "ttclid")[rng.integers(5)]
                add_u.append(with_code(tr_urls[i], name, click_value(name, rng)))
                add_y.append(cls)
                add_w.append(tr_w[i])
        tr_urls += add_u
        tr_y = np.concatenate([tr_y, add_y])
        tr_w = np.concatenate([tr_w, add_w])
    return tr_urls, tr_y, tr_w


def fit(use_a, use_b):
    tr_urls, tr_y, tr_w = training_rows(use_a, use_b)
    base = X.iloc[dev_idx].reset_index(drop=True)
    extra = features_of(tr_urls[len(dev_idx):]) if len(tr_urls) > len(dev_idx) else base.iloc[:0]
    Xtr = pd.concat([base, extra], ignore_index=True)
    return clone(config).fit(Xtr, tr_y, clf__sample_weight=tr_w), len(tr_urls)


def evaluate(model):
    s = {k: model.predict_proba(v)[:, 1] for k, v in FEATS.items()}
    p = s["corpus test"]
    tn, fp, fn, tp = confusion_matrix(y_test, (p >= 0.5).astype(int), labels=[0, 1]).ravel()
    m = {"corpus test PR-AUC": average_precision_score(y_test, p), "corpus test recall": tp / (tp + fn),
         "corpus test precision": tp / (tp + fp), "corpus test FPR": fp / (fp + tn),
         "corpus test Brier": brier_score_loss(y_test, p)}
    for name, metric in [("v5 sign-in pool", "FPR"), ("OpenPhish, original", "recall"),
                         ("drift test (v5 fresh OpenPhish)", "recall"), ("fresh legitimate v6", "FPR"),
                         ("Majestic top 1,000 (not in training)", "FPR")]:
        k, n = int((s[name] >= 0.5).sum()), len(s[name])
        lo, hi = wilson(k, n)
        m[f"{name} {metric}"] = k / n
        m[f"{name} {metric} CI low"], m[f"{name} {metric} CI high"] = lo, hi
        m[f"{name} n"] = n
    # sign-in vocabulary recall on corpus test phishing (reported only)
    sv = np.array([any(w in u.lower() for w in ("login", "signin", "sign-in", "account", "verify", "secure"))
                   for u in urls_test])
    ph = y_test == 1
    m["corpus test recall, phishing with sign-in words"] = float(((p >= 0.5) & ph & sv).sum() / (ph & sv).sum())
    # tracking probe
    pr = model.predict_proba(probe_X)[:, 1]
    m["tracking probe flagged (of 24)"] = int((pr >= 0.5).sum())
    m["_probe"] = pr
    # invariance, legitimate: flips among pairs whose URL alone is not flagged
    base_l = model.predict_proba(INV_BASE["legit"])[:, 1] < 0.5
    flips = pairs = 0
    for Xc in INV_X["legit"]:
        w = model.predict_proba(Xc)[:, 1] >= 0.5
        flips += int((w & base_l).sum())
        pairs += int(base_l.sum())
    m["invariance legit: flip rate"] = flips / pairs
    # invariance, phishing: recall with code (pooled) vs without
    rec_without = float((model.predict_proba(INV_BASE["phish"])[:, 1] >= 0.5).mean())
    rec_with = float(np.mean([(model.predict_proba(Xc)[:, 1] >= 0.5).mean() for Xc in INV_X["phish"]]))
    m["invariance phish: recall without code"], m["invariance phish: recall with code"] = rec_without, rec_with
    return m


ref_model, n_ref = fit(False, False)
ref = evaluate(ref_model)

# Gate: the rebuilt reference must reproduce v5's committed t37 values.
t37 = pd.read_csv(ML / "reports/v5/tables/t37_v5_deployment_rule.csv").set_index("condition")["v5"]
gate = {
    "corpus test PR-AUC": (ref["corpus test PR-AUC"], t37["2. corpus test PR-AUC"]),
    "corpus test recall": (ref["corpus test recall"], t37["3. corpus test recall"]),
    "OpenPhish, original recall": (ref["OpenPhish, original recall"], t37["4. OpenPhish recall, original"]),
    "drift test recall": (ref["drift test (v5 fresh OpenPhish) recall"], t37["5. OpenPhish recall, fresh"]),
    "v5 sign-in pool FPR": (ref["v5 sign-in pool FPR"], t37["1. sign-in FPR, v5 pool"]),
}
gate_ok = all(abs(a - b) < 1e-9 for a, b in gate.values())
print("GATE (rebuilt v5 reproduces committed t37):", gate_ok)
for k, (a, b) in gate.items():
    print(f"   {k:28s} rebuilt {a:.6f}  committed {b:.6f}")
if not gate_ok:
    sys.exit("Gate failed: the run stops, as the plan requires.")

arms, sizes = {}, {"v5 (reference)": n_ref}
for name, (ua, ub) in {"A": (True, False), "B": (False, True), "A+B": (True, True)}.items():
    model, n = fit(ua, ub)
    arms[name], sizes[name] = evaluate(model), n
    print(f"trained {name} on {n} rows")


def rule(c, fallback=False):
    lo_c = c["drift test (v5 fresh OpenPhish) recall CI low"]
    hi_r = ref["drift test (v5 fresh OpenPhish) recall CI high"]
    drift_change = c["drift test (v5 fresh OpenPhish) recall"] - ref["drift test (v5 fresh OpenPhish) recall"]
    rows = [
        ("1. tracking probe flagged (of 24)", ref["tracking probe flagged (of 24)"],
         c["tracking probe flagged (of 24)"], "<= 2", c["tracking probe flagged (of 24)"] <= 2),
        ("2. invariance, legitimate: flip rate", ref["invariance legit: flip rate"],
         c["invariance legit: flip rate"], "<= 0.05", c["invariance legit: flip rate"] <= 0.05),
        ("3. invariance, phishing: recall with code minus without", None,
         c["invariance phish: recall with code"] - c["invariance phish: recall without code"], ">= -0.02",
         c["invariance phish: recall with code"] - c["invariance phish: recall without code"] >= -0.02),
        ("4. drift test recall" + (" (fallback: may fall <= 0.03)" if fallback else ""),
         ref["drift test (v5 fresh OpenPhish) recall"], c["drift test (v5 fresh OpenPhish) recall"],
         ">= -0.03" if fallback else ">= +0.05, disjoint 95% CIs",
         drift_change >= -0.03 if fallback else (drift_change >= 0.05 and lo_c > hi_r)),
        ("5a. corpus test PR-AUC", ref["corpus test PR-AUC"], c["corpus test PR-AUC"], ">= -0.01",
         c["corpus test PR-AUC"] - ref["corpus test PR-AUC"] >= -0.01),
        ("5b. corpus test recall", ref["corpus test recall"], c["corpus test recall"], ">= -0.02",
         c["corpus test recall"] - ref["corpus test recall"] >= -0.02),
        ("5c. OpenPhish recall, original", ref["OpenPhish, original recall"], c["OpenPhish, original recall"],
         ">= -0.03", c["OpenPhish, original recall"] - ref["OpenPhish, original recall"] >= -0.03),
        ("6. sign-in FPR, v5 pool", ref["v5 sign-in pool FPR"], c["v5 sign-in pool FPR"], "<= +0.03",
         c["v5 sign-in pool FPR"] - ref["v5 sign-in pool FPR"] <= 0.03),
        ("7. FPR, fresh legitimate v6", ref["fresh legitimate v6 FPR"], c["fresh legitimate v6 FPR"], "<= v5",
         c["fresh legitimate v6 FPR"] <= ref["fresh legitimate v6 FPR"]),
    ]
    return pd.DataFrame(rows, columns=["condition", "v5", "candidate", "limit", "met"])


pd.set_option("display.width", 220)
pd.set_option("display.max_colwidth", 60)
r_ab = rule(arms["A+B"])
r_ab.to_csv(OUT / "t61_v6_deployment_rule_AB.csv", index=False)
print("\nDEPLOYMENT RULE, A+B:\n" + r_ab.to_string(index=False))
accepted = "A+B" if r_ab["met"].all() else None
if not accepted:
    r_a = rule(arms["A"], fallback=True)
    r_a.to_csv(OUT / "t62_v6_deployment_rule_A_fallback.csv", index=False)
    print("\nFALLBACK RULE, A alone:\n" + r_a.to_string(index=False))
    accepted = "A" if r_a["met"].all() else None
print("\nV6 ACCEPTED ARM:", accepted or "none (v5 stays deployed)")

all_m = pd.DataFrame({k: {m: v for m, v in d.items() if not m.startswith("_")}
                      for k, d in {"v5 (reference)": ref, **arms}.items()})
all_m.loc["training rows"] = pd.Series(sizes)
all_m.to_csv(OUT / "t63_v6_all_metrics.csv")
print("\n" + all_m.to_string())
probe = pd.DataFrame([{"page": p, "parameter": n, **{f"score {k}": round(float(d["_probe"][i]) * 100)
                                                      for k, d in {"v5": ref, **arms}.items()}}
                      for i, (p, n, _) in enumerate(probe_urls)])
probe.to_csv(OUT / "t60_tracking_probe.csv", index=False)
pd.DataFrame([{"set": "B phishing (OpenPhish 2026-09-01..11-26)", "urls": int((B.label == 1).sum())},
              {"set": "B legitimate (CC-MAIN-2026-39)", "urls": int((B.label == 0).sum())},
              *[{"set": k, "urls": len(v)} for k, v in SETS.items()]]).to_csv(OUT / "t64_v6_data.csv", index=False)
json.dump({"accepted": accepted}, open(OUT / "outcome.json", "w"))
