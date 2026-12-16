"""Download the two external datasets' URL and label columns (no page is ever visited).

Output goes to data/raw/ (git-ignored). PhreshPhish stores page HTML next to each URL; only the
url, label and date columns are read, through HTTP range requests.
"""
import io
import urllib.request

import pandas as pd
import pyarrow.parquet as pq
from huggingface_hub import HfFileSystem

from common import REPO

RAW = REPO / "data" / "raw"
REV = "eca603e0ecd4f698f8d4d226c088659e72681239"

if not (RAW / "phreshphish_test_urls.parquet").exists():
    fs = HfFileSystem()
    files = sorted(fs.glob(f"datasets/phreshphish/phreshphish@{REV}/data/test-*.parquet"))
    parts = []
    for f in files:
        with fs.open(f, "rb", block_size=2 ** 20) as h:
            parts.append(pq.ParquetFile(h).read(columns=["url", "label", "date"]).to_pandas())
        print(f.rsplit("/", 1)[-1], len(parts[-1]), flush=True)
    pd.concat(parts, ignore_index=True).to_parquet(RAW / "phreshphish_test_urls.parquet")

if not (RAW / "phiusiil_urls.parquet").exists():
    with urllib.request.urlopen("https://archive.ics.uci.edu/static/public/967/data.csv") as r:
        d = pd.read_csv(io.BytesIO(r.read()), usecols=["URL", "label"], encoding="utf-8-sig")
    d.rename(columns={"URL": "url"}).to_parquet(RAW / "phiusiil_urls.parquet")

for n in ("phreshphish_test_urls", "phiusiil_urls"):
    d = pd.read_parquet(RAW / f"{n}.parquet")
    print(n, d.shape, d["label"].value_counts().to_dict())
