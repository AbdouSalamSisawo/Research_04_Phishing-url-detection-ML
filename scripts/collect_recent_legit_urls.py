"""
Collect recent legitimate URLs of established domains from a Common Crawl crawl (model v6).

docs/v6_plan.md uses this twice:
  * TRAINING (part B): CC-MAIN-2026-39 (September 2026), any page the crawl fetched, in the same
    number as the v6 training phishing URLs.
  * EVALUATION ("fresh legitimate v6"): CC-MAIN-2026-47 (November 2026), only URLs with a query
    string, target 500.

Domains: Majestic Million ranks 1,001 and below (the top 1,000 stay a clean home-page probe),
without public suffixes, shared hosting, corpus domains, or any domain listed by --exclude.
The two uses draw from disjoint halves of the candidate domains (--half, by a hash of the domain),
so no domain is ever in both.

For each domain the script reads ONE randomly chosen compressed block of the crawl's index
entries for the domain's own host or its www. host (seeded by the domain, so reruns pick the same
block), keeps HTTP 200 HTML captures, and samples at most --per-domain distinct paths.
It reuses ClusterIndex from collect_signin_urls.py. Resumable through the .log.csv next to --out.

Usage (from the repository root):
    curl -o cc39.idx https://data.commoncrawl.org/cc-index/collections/CC-MAIN-2026-39/indexes/cluster.idx
    python scripts/collect_recent_legit_urls.py --crawl CC-MAIN-2026-39 --cluster-idx cc39.idx \\
        --half train --target 2500 --out data/augmentation/recent_legit_train_v6.csv --exclude ...
"""

from __future__ import annotations

import argparse
import bisect
import csv
import hashlib
import json
import random
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))

import pandas as pd  # noqa: E402

from collect_signin_urls import ClusterIndex, surt_host  # noqa: E402
from threatlens_features.domain_lists import is_shared_hosting, looks_like_public_suffix  # noqa: E402
from threatlens_features.feature_extractor import (  # noqa: E402
    URLValidationError,
    normalise_url_for_dedup,
    parse_url,
)

MAX_URL_LEN = 2048
MIN_RANK = 1001
_lock = threading.Lock()


def half_of(domain: str) -> str:
    return "train" if hashlib.sha1(domain.encode()).digest()[0] % 2 == 0 else "eval"


def domains_in(path: Path) -> set[str]:
    """Registrable domains in a CSV (domain column, else url column) or a plain URL list."""
    if path.suffix == ".csv":
        df = pd.read_csv(path)
        if "domain" in df:
            return set(df["domain"].astype(str).str.lower())
        urls = df["url"].astype(str)
    else:
        urls = path.read_text(encoding="utf-8").split()
    out = set()
    for u in urls:
        try:
            out.add(parse_url(u).registrable_domain.lower())
        except URLValidationError:
            pass
    return out


def captures(cluster: ClusterIndex, domain: str, seed: int) -> list[dict] | None:
    rng = random.Random(f"{seed}:{domain}")
    prefixes = [surt_host(domain), surt_host(f"www.{domain}")]
    blocks = []
    for pre in prefixes:
        lo = max(bisect.bisect_right(cluster.keys, pre) - 1, 0)
        hi = bisect.bisect_left(cluster.keys, pre + "￿")
        blocks += [cluster.locs[i] for i in range(lo, max(hi, lo + 1))]
    blocks = list(dict.fromkeys(blocks))
    lines = cluster.fetch(rng.choice(blocks))
    if lines is None:
        return None
    out = []
    for line in lines:
        key, ts, js = line.split(" ", 2)
        if not any(key.startswith(p) for p in prefixes):
            continue
        cap = json.loads(js)
        mime = cap.get("mime-detected") or cap.get("mime", "")
        if cap.get("status") == "200" and mime.startswith("text/html"):
            out.append({"url": cap["url"], "timestamp": ts})
    return out


def pick(caps, domain, per_domain, require_query, seed, corpus_canon):
    rng = random.Random(f"{seed}:{domain}:pick")
    by_path = {}
    for cap in caps:
        u = cap["url"].strip()
        if not u or len(u) > MAX_URL_LEN:
            continue
        try:
            p = parse_url(u)
        except URLValidationError:
            continue
        host = p.hostname.lower()
        if host not in (domain, f"www.{domain}") or (require_query and not p.query):
            continue
        canon = normalise_url_for_dedup(u)
        if canon in corpus_canon:
            continue
        by_path.setdefault((host.removeprefix("www."), p.path.rstrip("/").lower()), []).append(cap)
    paths = sorted(by_path)
    chosen = rng.sample(paths, min(per_domain, len(paths)))
    return [rng.choice(by_path[k]) for k in chosen]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--crawl", required=True)
    ap.add_argument("--cluster-idx", type=Path, required=True)
    ap.add_argument("--half", choices=("train", "eval"), required=True)
    ap.add_argument("--target", type=int, required=True)
    ap.add_argument("--per-domain", type=int, default=3)
    ap.add_argument("--require-query", action="store_true")
    ap.add_argument("--exclude", type=Path, action="append", default=[])
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    cluster = ClusterIndex(args.cluster_idx, args.crawl)
    corpus = pd.read_parquet(REPO / "data" / "processed" / "phishing_urls_clean.parquet", columns=["url", "domain"])
    corpus_canon = {normalise_url_for_dedup(u) for u in corpus["url"]}
    excluded = set(corpus["domain"].str.lower())
    for path in args.exclude:
        excluded |= domains_in(path)

    majestic = pd.read_csv(REPO / "data" / "raw" / "majestic_million.csv", usecols=["GlobalRank", "Domain"])
    cands = []
    for rank, dom in majestic.itertuples(index=False):
        dom = str(dom).strip().lower().rstrip(".")
        if (rank < MIN_RANK or dom in excluded or half_of(dom) != args.half
                or looks_like_public_suffix(dom) or is_shared_hosting(dom)):
            continue
        cands.append((int(rank), dom))
    random.Random(args.seed).shuffle(cands)

    log_path = args.out.with_suffix(".log.csv")
    done, have = set(), 0
    if log_path.exists():
        log = pd.read_csv(log_path)
        done = set(log.loc[log["result"] == "ok", "domain"])
    if args.out.exists():
        have = len(pd.read_csv(args.out))
    new_out, new_log = not args.out.exists(), not log_path.exists()
    out_fh = args.out.open("a", encoding="utf-8", newline="")
    log_fh = log_path.open("a", encoding="utf-8", newline="")
    out_w = csv.DictWriter(out_fh, ["url", "domain", "majestic_rank", "crawl", "capture_timestamp"])
    log_w = csv.DictWriter(log_fh, ["domain", "majestic_rank", "result", "kept"])
    if new_out:
        out_w.writeheader()
    if new_log:
        log_w.writeheader()

    queue = iter([c for c in cands if c[1] not in done])
    print(f"[{args.half}] have {have}, target {args.target}, {len(cands) - len(done)} domains available", flush=True)

    def work(item):
        rank, dom = item
        caps = captures(cluster, dom, args.seed)
        if caps is None:
            return item, "error", []
        return item, "ok", pick(caps, dom, args.per_domain, args.require_query, args.seed, corpus_canon)

    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        running = {ex.submit(work, c) for c in [next(queue, None) for _ in range(args.workers)] if c}
        n = 0
        while running:
            fut = next(as_completed(running))
            running.remove(fut)
            (rank, dom), result, rows = fut.result()
            room = max(args.target - have, 0)
            rows = rows[:room]
            for r in rows:
                out_w.writerow({"url": r["url"], "domain": dom, "majestic_rank": rank, "crawl": args.crawl,
                                "capture_timestamp": r["timestamp"]})
            log_w.writerow({"domain": dom, "majestic_rank": rank, "result": result, "kept": len(rows)})
            out_fh.flush()
            log_fh.flush()
            have += len(rows)
            n += 1
            if n % 50 == 0:
                print(f"[{args.half}] queried {n}, collected {have}", flush=True)
            if have < args.target:
                nxt = next(queue, None)
                if nxt:
                    running.add(ex.submit(work, nxt))
    out_fh.close()
    log_fh.close()
    print(f"[{args.half}] finished with {have} URLs", flush=True)


if __name__ == "__main__":
    main()
