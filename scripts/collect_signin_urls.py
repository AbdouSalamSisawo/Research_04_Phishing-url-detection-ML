"""
Collect genuine sign-in and account URLs of established sites from the Common Crawl index.

Why: the labelled corpus's legitimate class is mostly crawled homepages and content
pages. Only 0.8% of its legitimate URLs contain sign-in vocabulary, against 22.5% of
phishing URLs, so a model trained on it learns that sign-in words mean phishing and
flags the real sign-in pages of large services. This script gathers real counter-
examples: URLs that Common Crawl actually fetched (HTTP 200, HTML) on long-established
domains, whose address contains sign-in vocabulary.

Design (used by notebooks/v4_signin_augmentation.ipynb):
  * Crawl CC-MAIN-2020-40 (September 2020), the same era as the labelled corpus, so the
    augmentation does not differ from it in time.
  * Domains come from the Majestic Million snapshot in data/raw (CC BY 3.0), with public
    suffixes and shared-hosting platforms removed (threatlens_features/domain_lists.py,
    the same rules the application uses). Domains that already occur in the labelled
    corpus are skipped, so no domain crosses between the corpus and the augmentation.
  * Hosts are limited to the listed domain itself or one account-style subdomain of it
    (login., accounts., secure. ...); user-chosen subdomains are never collected.
  * Majestic ranks 1-1,000 form the EVALUATION pool and ranks 1,001+ the TRAINING pool,
    so the sign-in pages of the most popular services are only ever used for testing,
    and the notebook's Majestic top-1,000 homepage probe stays uncontaminated.
  * At most --per-domain URLs per domain, with distinct paths.

The script is resumable: every domain it queries is recorded in a log next to the
output, and a rerun skips those that succeeded. Output columns: url, domain, majestic_rank, pool,
crawl, capture_timestamp.

v5 evaluation pool: sign-in pages of domains ranked above 10,000 (outside the application's
established-site list) that no earlier collection queried:
    python scripts/collect_signin_urls.py --cluster-idx cluster.idx --only-pool eval --min-rank 10001 \
        --exclude-log data/augmentation/legit_signin_urls.log.csv --eval-target 400 \
        --out data/augmentation/v5_eval_signin_urls.csv

Usage (from the repository root):
    curl -o cluster.idx https://data.commoncrawl.org/cc-index/collections/CC-MAIN-2020-40/indexes/cluster.idx
    python scripts/collect_signin_urls.py --cluster-idx cluster.idx --train-target 800 --eval-target 600
"""

from __future__ import annotations

import argparse
import bisect
import csv
import http.client
import json
import random
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

import pandas as pd  # noqa: E402

from threatlens_features.domain_lists import (  # noqa: E402
    ACCOUNT_LABELS,
    is_shared_hosting,
    looks_like_public_suffix,
)
from threatlens_features.feature_extractor import (  # noqa: E402
    URLValidationError,
    normalise_url_for_dedup,
    parse_url,
)

# A URL counts as a sign-in or account page when a whole path segment is a sign-in word
# (/login, /signin.php, /account/, /oauth2/authorize ...) or its host is an account-style
# subdomain (accounts., login., secure. ...). Words inside article slugs do not count.
SIGNIN_SEGMENTS = frozenset({
    "login", "logon", "signin", "signon", "logins", "account", "accounts", "myaccount",
    "useraccount", "userlogin", "accountlogin", "customerlogin", "memberlogin", "securelogin",
    "loginpage", "auth", "oauth", "oauth2", "authorize", "authorise", "authenticate", "sso",
    "secure", "password", "forgotpassword", "resetpassword", "verify",
})
_EXT_RE = re.compile(r"\.(php|html?|aspx?|jsp|do|cgi|srf|action)$", re.I)
_SIGNIN_HOST_LABELS = frozenset({"login", "logon", "signin", "sign-in", "auth", "account", "accounts",
                                 "myaccount", "secure", "sso", "id", "passport", "identity"})
# Coarse pre-filter for the index query (the exact test is is_signin_url below).
CC_FILTER = (r".*[/.](log-?in|log-?on|sign-?in|sign-?on|my-?account|accounts?|o?auth2?|authori[sz]e|"
             r"authenticate|sso|secure|password|verify)([/.?&=#].*|$)")


def is_signin_url(parsed) -> bool:
    if parsed.hostname.split(".")[0] in _SIGNIN_HOST_LABELS:
        return True
    for seg in parsed.path.lower().split("/"):
        seg = _EXT_RE.sub("", seg).replace("-", "").replace("_", "")
        if seg in SIGNIN_SEGMENTS:
            return True
    return False


USER_AGENT = "ThreatLens-AI-research/1.0 (phishing-URL study; Common Crawl index queries)"
MAX_URL_LEN = 2048
EVAL_MAX_RANK = 1000

_lock = threading.Lock()


def eligible_host(host: str, domain: str) -> bool:
    if host == domain:
        return True
    first, _, rest = host.partition(".")
    return rest == domain and first in ACCOUNT_LABELS


def query_cc(crawl: str, domain: str, limit: int, retries: int = 4) -> list[dict] | None:
    """Captures for *.domain matching the sign-in filter; None if the index kept failing."""
    params = [
        ("url", f"*.{domain}"), ("output", "json"), ("limit", str(limit)),
        ("fl", "url,status,mime,timestamp"),
        ("filter", "status:200"), ("filter", "mime:text/html"), ("filter", f"~url:{CC_FILTER}"),
    ]
    url = f"https://index.commoncrawl.org/{crawl}-index?" + urllib.parse.urlencode(params)
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=120) as resp:
                text = resp.read().decode("utf-8", "replace")
            return [json.loads(line) for line in text.splitlines() if line.strip().startswith("{")]
        except urllib.error.HTTPError as exc:
            if exc.code == 404:  # no captures for this domain
                return []
            time.sleep(5 * (attempt + 1))
        except (urllib.error.URLError, TimeoutError, OSError):
            time.sleep(5 * (attempt + 1))
    return None


# --- Local lookup in the crawl's own index files ------------------------------------------
# The index server answers from cdx-*.gz shards that are also published on
# data.commoncrawl.org, together with cluster.idx: the first key of every ~3,000-line
# compressed block. Looking a key up in cluster.idx and range-requesting only the matching
# blocks gives the same captures without the index server (which rate-limits heavily).

# Paths where sites commonly put sign-in and account pages (SURT keys are lower-case).
SIGNIN_PATH_PREFIXES = (
    "/login", "/log-in", "/logon", "/signin", "/sign-in", "/sign_in", "/account", "/accounts",
    "/myaccount", "/my-account", "/auth", "/oauth", "/sso", "/secure", "/password", "/user/login",
    "/users/sign_in", "/users/login", "/customer/account", "/member/login", "/members/login",
    "/en/login", "/en-us/login", "/us/en/login", "/ap/signin", "/session/new", "/idp",
)
MAX_BLOCKS_PER_PREFIX = 2
MAX_CACHED_BLOCKS = 64  # neighbouring domains often share a block; more only costs memory


def surt_host(host: str) -> str:
    return ",".join(reversed(host.split("."))) + ")"


class ClusterIndex:
    def __init__(self, path: Path, crawl: str) -> None:
        self.keys: list[str] = []
        self.locs: list[tuple[str, int, int]] = []
        with path.open(encoding="utf-8") as fh:
            for line in fh:
                key_ts, shard, offset, length, _ = line.rstrip("\n").split("\t")
                self.keys.append(key_ts.split(" ")[0])
                self.locs.append((shard, int(offset), int(length)))
        self.base = f"https://data.commoncrawl.org/cc-index/collections/{crawl}/indexes/"
        self._cache: OrderedDict[tuple[str, int, int], list[str]] = OrderedDict()

    def blocks_for(self, prefix: str) -> list[tuple[str, int, int]]:
        lo = max(bisect.bisect_right(self.keys, prefix) - 1, 0)
        hi = bisect.bisect_left(self.keys, prefix + "￿")
        return self.locs[lo:max(hi, lo + 1)][:MAX_BLOCKS_PER_PREFIX]

    def fetch(self, loc: tuple[str, int, int], retries: int = 4) -> list[str] | None:
        with _lock:
            if loc in self._cache:
                return self._cache[loc]
        shard, offset, length = loc
        req = urllib.request.Request(self.base + shard, headers={
            "User-Agent": USER_AGENT, "Range": f"bytes={offset}-{offset + length - 1}"})
        for attempt in range(retries):
            try:
                with urllib.request.urlopen(req, timeout=60) as resp:
                    raw = resp.read()
                lines = zlib.decompress(raw, 16 + zlib.MAX_WBITS).decode("utf-8", "replace").splitlines()
                with _lock:
                    self._cache[loc] = lines
                    while len(self._cache) > MAX_CACHED_BLOCKS:
                        self._cache.popitem(last=False)
                return lines
            except (urllib.error.URLError, TimeoutError, OSError, zlib.error, http.client.HTTPException):
                time.sleep(3 * (attempt + 1))
        return None

    def captures(self, domain: str) -> list[dict] | None:
        prefixes = []
        for host in (domain, f"www.{domain}"):
            prefixes += [surt_host(host) + p for p in SIGNIN_PATH_PREFIXES]
        prefixes += [surt_host(f"{label}.{domain}") for label in sorted(_SIGNIN_HOST_LABELS)]
        wanted: dict[tuple[str, int, int], None] = {}
        for pre in prefixes:
            for loc in self.blocks_for(pre):
                wanted[loc] = None
        out, failed = [], False
        for loc in wanted:
            lines = self.fetch(loc)
            if lines is None:
                failed = True
                continue
            for line in lines:
                key, ts, js = line.split(" ", 2)
                if not any(key.startswith(p) for p in prefixes):
                    continue
                cap = json.loads(js)
                mime = cap.get("mime-detected") or cap.get("mime", "")
                if cap.get("status") == "200" and mime.startswith("text/html"):
                    out.append({"url": cap["url"], "timestamp": ts})
        return None if failed and not out else out


def pick(captures: list[dict], domain: str, per_domain: int) -> list[dict]:
    chosen, seen_paths, seen_canon = [], set(), set()
    for cap in captures:
        u = cap.get("url", "").strip()
        if not u or len(u) > MAX_URL_LEN:
            continue
        try:
            p = parse_url(u)
        except URLValidationError:
            continue
        host = p.hostname.lower()
        if not eligible_host(host, domain) or not is_signin_url(p):
            continue
        canon = normalise_url_for_dedup(u)
        path_key = (host.removeprefix("www."), p.path.rstrip("/").lower())
        if canon in seen_canon or path_key in seen_paths:
            continue
        seen_canon.add(canon)
        seen_paths.add(path_key)
        chosen.append({"url": u, "capture_timestamp": cap.get("timestamp", "")})
        if len(chosen) >= per_domain:
            break
    return chosen


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--crawl", default="CC-MAIN-2020-40")
    ap.add_argument("--per-domain", type=int, default=3)
    ap.add_argument("--train-target", type=int, default=1200)
    ap.add_argument("--eval-target", type=int, default=400)
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--out", type=Path, default=REPO / "data" / "augmentation" / "legit_signin_urls.csv")
    ap.add_argument("--source", choices=("cluster", "index"), default="cluster",
                    help="cluster: range-read the crawl's index files (default); index: the index server API")
    ap.add_argument("--cluster-idx", type=Path,
                    help="local copy of <crawl>/indexes/cluster.idx (required for --source cluster)")
    ap.add_argument("--min-rank", type=int, default=1,
                    help="skip domains ranked better than this (v5: 10001, outside the established-site list)")
    ap.add_argument("--only-pool", choices=("eval", "train"),
                    help="label every collected URL with this pool and query no other (v5 uses eval)")
    ap.add_argument("--exclude-log", type=Path, action="append", default=[],
                    help="query log of an earlier collection; its domains are never queried again")
    args = ap.parse_args()
    cluster = ClusterIndex(args.cluster_idx, args.crawl) if args.source == "cluster" else None

    majestic = pd.read_csv(REPO / "data" / "raw" / "majestic_million.csv", usecols=["GlobalRank", "Domain"])
    corpus = pd.read_parquet(REPO / "data" / "processed" / "phishing_urls_clean.parquet", columns=["domain"])
    corpus_domains = set(corpus["domain"].str.lower())

    excluded = set()
    for path in args.exclude_log:
        excluded |= set(pd.read_csv(path)["domain"])

    candidates = []
    for rank, dom in majestic.itertuples(index=False):
        dom = str(dom).strip().lower().rstrip(".")
        if (rank < args.min_rank or dom in excluded or looks_like_public_suffix(dom)
                or is_shared_hosting(dom) or dom in corpus_domains):
            continue
        pool = args.only_pool or ("eval" if rank <= EVAL_MAX_RANK else "train")
        candidates.append((int(rank), dom, pool))
    rng = random.Random(42)
    pools = {p: [c for c in candidates if c[2] == p] for p in ("eval", "train")}
    for p in pools.values():
        rng.shuffle(p)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    log_path = args.out.with_suffix(".log.csv")
    done: set[str] = set()
    counts = {"eval": 0, "train": 0}
    if log_path.exists():
        log = pd.read_csv(log_path)
        done = set(log.loc[log["result"] == "ok", "domain"])  # failed lookups are retried
    if args.out.exists():
        prev = pd.read_csv(args.out)
        counts.update(prev["pool"].value_counts().to_dict())
    new_out, new_log = not args.out.exists(), not log_path.exists()
    out_fh = args.out.open("a", encoding="utf-8", newline="")
    log_fh = log_path.open("a", encoding="utf-8", newline="")
    out_w = csv.DictWriter(out_fh, ["url", "domain", "majestic_rank", "pool", "crawl", "capture_timestamp"])
    log_w = csv.DictWriter(log_fh, ["domain", "majestic_rank", "pool", "result", "kept"])
    if new_out:
        out_w.writeheader()
    if new_log:
        log_w.writeheader()

    targets = {"eval": args.eval_target, "train": args.train_target}

    def work(item):
        rank, dom, pool = item
        caps = cluster.captures(dom) if cluster else query_cc(args.crawl, dom, limit=60)
        if caps is None:
            return item, "error", []
        return item, "ok", pick(caps, dom, args.per_domain)

    for pool in ("eval", "train"):
        if args.only_pool and pool != args.only_pool:
            continue
        queue = [c for c in pools[pool] if c[1] not in done]
        print(f"[{pool}] have {counts.get(pool, 0)}, target {targets[pool]}, {len(queue)} domains left", flush=True)
        with ThreadPoolExecutor(max_workers=args.workers) as ex:
            it = iter(queue)
            running = set()
            for _ in range(args.workers):
                nxt = next(it, None)
                if nxt:
                    running.add(ex.submit(work, nxt))
            n_done = 0
            while running:
                fut = next(as_completed(running))
                running.remove(fut)
                (rank, dom, pl), result, rows = fut.result()
                with _lock:
                    for r in rows:
                        out_w.writerow({"url": r["url"], "domain": dom, "majestic_rank": rank, "pool": pl,
                                        "crawl": args.crawl, "capture_timestamp": r["capture_timestamp"]})
                    log_w.writerow({"domain": dom, "majestic_rank": rank, "pool": pl, "result": result,
                                    "kept": len(rows)})
                    out_fh.flush()
                    log_fh.flush()
                    counts[pl] = counts.get(pl, 0) + len(rows)
                n_done += 1
                if n_done % 25 == 0:
                    print(f"[{pool}] queried {n_done}, collected {counts[pool]}", flush=True)
                if counts[pool] < targets[pool]:
                    nxt = next(it, None)
                    if nxt:
                        running.add(ex.submit(work, nxt))
        print(f"[{pool}] finished with {counts[pool]} URLs", flush=True)
    out_fh.close()
    log_fh.close()


if __name__ == "__main__":
    main()
