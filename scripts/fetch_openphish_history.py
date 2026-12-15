"""
Build a fresh OpenPhish evaluation set for model v5 from the public feed's Git history.

The OpenPhish community feed (https://openphish.com/feed.txt) redirects to
github.com/openphish/public_feed, where every update is a commit. This script takes the last
commit of each day in a date range, unions those snapshots, and keeps URLs that

  * are not in the study's original snapshot (data/raw/openphish_feed.txt),
  * do not occur in the labelled corpus, by normalised URL or by registrable domain,
  * parse with the application's own parser,

with at most --per-domain URLs per registrable domain, so that one campaign cannot dominate.

Output: data/raw/openphish_fresh_v5.txt (one URL per line; not committed, like the other raw
files) and data/augmentation/openphish_fresh_v5.commits.csv (the commits used, committed, so the
set can be rebuilt exactly).

Usage (from the repository root):
    python scripts/fetch_openphish_history.py --since 2026-11-27 --until 2026-12-13

v6 training phishing (docs/v6_plan.md): the window before v5's fresh set, sharing no URL or
registrable domain with it, capped at 2,500:
    python scripts/fetch_openphish_history.py --since 2026-09-01 --until 2026-11-26 \
        --exclude-urls data/raw/openphish_fresh_v5.txt --cap 2500 \
        --out data/raw/openphish_train_v6.txt --commits-out data/augmentation/openphish_train_v6.commits.csv
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import sys
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

import pandas as pd  # noqa: E402

from threatlens_features.feature_extractor import (  # noqa: E402
    URLValidationError,
    normalise_url_for_dedup,
    parse_url,
)

API = "https://api.github.com/repos/openphish/public_feed/commits"
RAW = "https://raw.githubusercontent.com/openphish/public_feed/{sha}/feed.txt"
USER_AGENT = "ThreatLens-AI-research/1.0 (phishing-URL study)"


def get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read()


def daily_commits(since: str, until: str) -> list[dict]:
    commits, page = [], 1
    while True:
        batch = json.loads(get(f"{API}?path=feed.txt&since={since}T00:00:00Z&until={until}T23:59:59Z"
                               f"&per_page=100&page={page}"))
        if not batch:
            break
        commits += [{"sha": c["sha"], "date": c["commit"]["committer"]["date"]} for c in batch]
        page += 1
    last_per_day: dict[str, dict] = {}
    for c in sorted(commits, key=lambda c: c["date"]):
        last_per_day[c["date"][:10]] = c
    return [last_per_day[d] for d in sorted(last_per_day)]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", required=True)
    ap.add_argument("--until", required=True)
    ap.add_argument("--per-domain", type=int, default=3)
    ap.add_argument("--commits", type=Path, help="rebuild from this commit list instead of the API")
    ap.add_argument("--out", type=Path, default=REPO / "data" / "raw" / "openphish_fresh_v5.txt")
    ap.add_argument("--commits-out", type=Path,
                    default=REPO / "data" / "augmentation" / "openphish_fresh_v5.commits.csv")
    ap.add_argument("--exclude-urls", type=Path, action="append", default=[],
                    help="URL list whose URLs AND registrable domains are excluded (v6: v5's fresh set)")
    ap.add_argument("--cap", type=int, help="keep a random sample of at most this many URLs (seed 42)")
    args = ap.parse_args()

    commits_path = args.commits_out
    if args.commits:
        commits = pd.read_csv(args.commits).to_dict("records")
    else:
        commits = daily_commits(args.since, args.until)

    old = {normalise_url_for_dedup(u) for u in
           (REPO / "data" / "raw" / "openphish_feed.txt").read_text(encoding="utf-8").split()}
    corpus = pd.read_parquet(REPO / "data" / "processed" / "phishing_urls_clean.parquet", columns=["url", "domain"])
    corpus_urls = {normalise_url_for_dedup(u) for u in corpus["url"]}
    corpus_domains = set(corpus["domain"].str.lower())
    for path in args.exclude_urls:
        for u in path.read_text(encoding="utf-8").split():
            try:
                corpus_domains.add(parse_url(u).registrable_domain.lower())
            except URLValidationError:
                continue
            old.add(normalise_url_for_dedup(u))

    seen, per_domain, kept = set(), {}, []
    for c in commits:
        c["urls"] = 0
        for u in get(RAW.format(sha=c["sha"])).decode("utf-8", "replace").split():
            try:
                p = parse_url(u)
            except URLValidationError:
                continue
            canon = normalise_url_for_dedup(u)
            dom = p.registrable_domain.lower()
            if canon in seen or canon in old or canon in corpus_urls or dom in corpus_domains:
                continue
            seen.add(canon)
            c["urls"] += 1
            per_domain.setdefault(dom, []).append(u)

    rng = random.Random(42)
    for dom in sorted(per_domain):
        urls = per_domain[dom]
        kept += urls if len(urls) <= args.per_domain else rng.sample(urls, args.per_domain)

    if args.cap and len(kept) > args.cap:
        kept = rng.sample(kept, args.cap)
    out = args.out
    out.write_text("\n".join(kept) + "\n", encoding="utf-8")
    with commits_path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, ["date", "sha", "urls"])
        w.writeheader()
        w.writerows({"date": c["date"], "sha": c["sha"], "urls": c["urls"]} for c in commits)
    print(f"{len(commits)} daily snapshots, {len(seen)} new URLs on {len(per_domain)} domains, kept {len(kept)}")


if __name__ == "__main__":
    main()
