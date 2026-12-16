"""S3 (additional baselines) and S4 (leakage with uncertainty). See PROTOCOL.md."""
import json
import time

import numpy as np
import pandas as pd
import torch
from scipy import stats
from scipy.stats import loguniform
from sklearn.base import clone
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, average_precision_score
from sklearn.model_selection import ParameterSampler, StratifiedGroupKFold, StratifiedKFold
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.utils.parallel import Parallel, delayed

from common import OUT, SEED, corpus, fx, hgb, metrics

urls, X, y, g, dev, te = corpus()
C = np.array([fx.canonical_feature_url(u) for u in urls])
yd, gd = y[dev], g[dev]
XA = X.to_numpy()
cv = list(StratifiedGroupKFold(5, shuffle=True, random_state=SEED).split(dev, yd, gd))
rep = [s for r in range(3) for s in StratifiedGroupKFold(5, shuffle=True, random_state=SEED + 100 + r).split(dev, yd, gd)]
save = lambda rows, name: pd.DataFrame(rows).to_csv(OUT / f"{name}.csv", index=False)  # noqa: E731
JOBS = 6


def score(est, data, a, b):
    p = clone(est).fit(data[a], y[a]).predict_proba(data[b])[:, 1]
    return average_precision_score(y[b], p)


def tune(configs, build, data):
    r = Parallel(n_jobs=JOBS)(delayed(score)(build(c), data, dev[a], dev[b]) for c in configs for a, b in cv)
    return np.array(r).reshape(len(configs), 5).mean(1)


# ------------------------------------------------------------ character CNN
MAXLEN = 200
B = np.zeros((len(C), MAXLEN), dtype=np.int64)
for i, u in enumerate(C):
    s = [min(ord(ch), 127) + 1 for ch in u[:MAXLEN]]
    B[i, :len(s)] = s
B = torch.from_numpy(B)


class CharCNN(torch.nn.Module):
    def __init__(self):
        super().__init__()
        self.emb = torch.nn.Embedding(129, 32, padding_idx=0)
        self.conv = torch.nn.ModuleList([torch.nn.Conv1d(32, 128, k) for k in (3, 4, 5, 6)])
        self.head = torch.nn.Sequential(torch.nn.Dropout(0.5), torch.nn.Linear(512, 256), torch.nn.ReLU(),
                                        torch.nn.Linear(256, 1))

    def forward(self, t):
        e = self.emb(t).transpose(1, 2)
        return self.head(torch.cat([torch.relu(c(e)).amax(2) for c in self.conv], 1)).squeeze(1)


def cnn(a, b, lr, epochs, each=False, seed=SEED):
    """Train on rows a, return phishing probabilities for rows b (after every epoch if each=True)."""
    torch.manual_seed(seed)
    m, out = CharCNN(), []
    opt, loss = torch.optim.Adam(m.parameters(), lr=lr), torch.nn.BCEWithLogitsLoss()
    ya = torch.from_numpy(y[a].astype(np.float32))
    for ep in range(epochs):
        m.train()
        for k in torch.randperm(len(a)).split(64):
            opt.zero_grad()
            loss(m(B[a[k.numpy()]]), ya[k]).backward()
            opt.step()
        if each or ep == epochs - 1:
            m.eval()
            with torch.no_grad():
                out.append(torch.sigmoid(torch.cat([m(B[c]) for c in np.array_split(b, max(8, len(b) // 1024))])).numpy())
    return out if each else out[-1]


def cnn_job(a, b, lr, epochs, each):
    torch.set_num_threads(1)
    return cnn(a, b, lr, epochs, each)


if __name__ == "__main__":
    t0, rows = time.time(), []
    # -------------------------------------------------------- S3 tuning
    space = {"hidden_layer_sizes": [(64,), (128,), (64, 32), (128, 64), (256, 128)], "alpha": loguniform(1e-5, 1e-1),
             "learning_rate_init": loguniform(3e-4, 1e-2), "batch_size": [64, 128, 256], "activation": ["relu", "tanh"]}
    cfg = list(ParameterSampler(space, 40, random_state=SEED))
    mlp = lambda c: Pipeline([("s", StandardScaler()), ("clf", MLPClassifier(max_iter=300, early_stopping=True,  # noqa: E731
                                                                          random_state=SEED, **c))])
    s = tune(cfg, mlp, XA)
    best_mlp = mlp(cfg[int(s.argmax())])
    rows.append({"model": "tuned MLP", "configurations": 40, "tuning_pr_auc": s.max(), "best": json.dumps(cfg[int(s.argmax())], default=str)})
    print(rows[-1], round(time.time() - t0), flush=True)

    ng = [{"n": n, "C": c} for n in (3, 4, 5) for c in (1, 10, 100, 1000)]
    ngram = lambda c: Pipeline([("t", TfidfVectorizer(analyzer="char", ngram_range=(1, c["n"]), min_df=2, sublinear_tf=True,  # noqa: E731
                                                      lowercase=False)),
                                ("clf", LogisticRegression(C=c["C"], solver="liblinear", max_iter=2000))])
    s = tune(ng, ngram, C)
    best_ng = ngram(ng[int(s.argmax())])
    rows.append({"model": "character n-gram logistic regression", "configurations": 12, "tuning_pr_auc": s.max(), "best": json.dumps(ng[int(s.argmax())])})
    print(rows[-1], round(time.time() - t0), flush=True)

    lrs, grid = (1e-3, 3e-4), []
    r = Parallel(n_jobs=JOBS)(delayed(cnn_job)(dev[a], dev[b], lr, 15, True) for lr in lrs for a, b in cv)
    for i, lr in enumerate(lrs):
        for ep in range(15):
            grid.append((np.mean([average_precision_score(yd[cv[k][1]], r[i * 5 + k][ep]) for k in range(5)]), lr, ep + 1))
    ap, lr, ep = max(grid)
    rows.append({"model": "character CNN", "configurations": 30, "tuning_pr_auc": ap, "best": json.dumps({"lr": lr, "epochs": ep})})
    print(rows[-1], round(time.time() - t0), flush=True)
    save(rows, "s3_tuning")

    # -------------------------------------------------------- S3 comparison
    R = {"histogram gradient boosting (v3)": Parallel(n_jobs=JOBS)(delayed(score)(hgb(), XA, dev[a], dev[b]) for a, b in rep),
         "tuned MLP": Parallel(n_jobs=JOBS)(delayed(score)(best_mlp, XA, dev[a], dev[b]) for a, b in rep),
         "character n-gram logistic regression": Parallel(n_jobs=JOBS)(delayed(score)(best_ng, C, dev[a], dev[b]) for a, b in rep)}
    pc = Parallel(n_jobs=JOBS)(delayed(cnn_job)(dev[a], dev[b], lr, ep, False) for a, b in rep)
    R["character CNN"] = [average_precision_score(yd[b], q) for (a, b), q in zip(rep, pc)]
    P = {"histogram gradient boosting (v3)": hgb().fit(XA[dev], yd).predict_proba(XA[te])[:, 1],
         "tuned MLP": clone(best_mlp).fit(XA[dev], yd).predict_proba(XA[te])[:, 1],
         "character n-gram logistic regression": clone(best_ng).fit(C[dev], yd).predict_proba(C[te])[:, 1],
         "character CNN": cnn(dev, te, lr, ep)}
    np.savez_compressed(OUT / "s3_test_probabilities.npz", y=y[te], **{k.split(" (")[0].replace(" ", "_"): v for k, v in P.items()})
    ref, ratio = np.array(R["histogram gradient boosting (v3)"]), np.mean([len(b) / len(a) for a, b in rep])
    cmp = []
    for n, v in R.items():
        d = ref - np.array(v)
        row = {"model": n, "cv_pr_auc_mean": np.mean(v), "cv_pr_auc_sd": np.std(v, ddof=1), "difference_from_v3": d.mean()}
        if d.any():
            t = d.mean() / np.sqrt((1 / 15 + ratio) * d.var(ddof=1))
            row |= {"t": t, "p_corrected": 2 * stats.t.sf(abs(t), 14)}
        tm = metrics(y[te], P[n])
        row |= {"test_pr_auc": average_precision_score(y[te], P[n]), "test_roc_auc": tm["roc_auc"], "test_recall": tm["recall"],
                "test_fpr": tm["fpr"], "test_accuracy": accuracy_score(y[te], P[n] >= .5)}
        cmp.append(row)
    cmp = pd.DataFrame(cmp)
    k = cmp["p_corrected"].dropna().sort_values()
    cmp.loc[k.index, "p_holm"] = np.minimum(np.maximum.accumulate(k.to_numpy() * np.arange(len(k), 0, -1)), 1)
    save(cmp, "s3_comparison")
    print(cmp.round(4).to_string(), round(time.time() - t0), flush=True)

    # -------------------------------------------------------- S4
    def leak(est, data, a, b):
        p = clone(est).fit(data[a], y[a]).predict_proba(data[b])[:, 1]
        seen, ok = np.isin(g[b], g[a]), (p >= .5) == y[b]
        return {"pr_auc": average_precision_score(y[b], p), "accuracy": ok.mean(), "seen_share": seen.mean(),
                "accuracy_seen": ok[seen].mean() if seen.any() else np.nan, "accuracy_unseen": ok[~seen].mean()}
    jobs, every = [], np.arange(len(y))
    for mn, est, data in (("histogram gradient boosting", hgb(), XA), ("character n-gram logistic regression", best_ng, C)):
        for r_ in range(10):
            for pn, sp in (("random", StratifiedKFold(5, shuffle=True, random_state=r_).split(every, y)),
                           ("domain-grouped", StratifiedGroupKFold(5, shuffle=True, random_state=r_).split(every, y, g))):
                jobs += [(mn, est, data, r_, pn, a, b) for a, b in sp]
    v = Parallel(n_jobs=JOBS)(delayed(leak)(e, d, a, b) for _, e, d, _, _, a, b in jobs)
    L = pd.DataFrame([{"model": j[0], "repeat": j[3], "protocol": j[4], **q} for j, q in zip(jobs, v)])
    L = L.groupby(["model", "repeat", "protocol"]).mean().reset_index()
    save(L, "s4_leakage_repeats")
    out = []
    for mn, q in L.groupby("model"):
        w = q.pivot(index="repeat", columns="protocol")
        for met in ("pr_auc", "accuracy"):
            d = w[met]["random"] - w[met]["domain-grouped"]
            out.append({"model": mn, "metric": met, "random": w[met]["random"].mean(), "grouped": w[met]["domain-grouped"].mean(),
                        "inflation_mean": d.mean(), "inflation_min": d.min(), "inflation_max": d.max(), "inflation_sd": d.std(ddof=1),
                        "seen_share_random": w["seen_share"]["random"].mean(),
                        "accuracy_seen_random": w["accuracy_seen"]["random"].mean(),
                        "accuracy_unseen_random": w["accuracy_unseen"]["random"].mean()})
    save(out, "s4_leakage_summary")
    print(pd.DataFrame(out).round(4).to_string(), round(time.time() - t0), flush=True)
