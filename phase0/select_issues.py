"""Pick the phase 0 issues with a fixed seed and write phase0/issues.json. Downloads no repos.

25 from SWE-bench Verified: the authors published both models' answers for these, so we can check our setup.
25 from SWE-bench-Live: newer issues, from repos that appear in none of CodeScout's training sources.

Training sources excluded: SWE-smith, SWE-Gym, and SWE-rebench (also released by the authors as training data).
Live issues are excluded by repo. Verified shares no issue with them, but shares 7 repos with SWE-rebench.

Usage: python -m phase0.select_issues CACHE_DIR
"""
import hashlib
import io
import json
import random
import re
import sys
import urllib.request
from pathlib import Path

import pyarrow.parquet as pq

from .truth import truth

SEED = 20261217
HF = "https://huggingface.co/datasets/"
VERIFIED = HF + "OpenHands/SWE-bench_Verified-locagent/resolve/ffa2f8bf98d03bc317695ad31594cd080d503a76/data/test-00000-of-00001.parquet"
LIVE = HF + "SWE-bench-Live/SWE-bench-Live/resolve/babb27e45e072219195db7a744bbf0d3c1a36e56/data/verified-00000-of-00001.parquet"
GYM = HF + "OpenHands/SWE-Gym-code-search/resolve/1ac367bc9c3ce64ae04d70c742a419615c06d6e4/data/train-00000-of-00001.parquet"
REBENCH = HF + "OpenHands/SWE-rebench-code-search/resolve/b4e0432105eef4bf7b2f4cfad41b9167af3f418c/data/train-00000-of-00001.parquet"
SMITH = "runs/ref/codescout/data/swe_smith/train.parquet"  # from the cloned CodeScout repo
PER_SET = 25
MAX_PER_REPO = {"verified": 4, "live": 1}


class RangeFile(io.RawIOBase):
    """Read a remote parquet file by byte range, so only the needed columns are fetched."""
    def __init__(self, url):
        r = urllib.request.urlopen(urllib.request.Request(url, method="HEAD"))
        self.url, self.n, self.p = r.url, int(r.headers["Content-Length"]), 0

    def seekable(self): return True
    def readable(self): return True
    def tell(self): return self.p

    def seek(self, o, whence=0):
        self.p = o + (0, self.p, self.n)[whence]
        return self.p

    def readinto(self, b):
        if self.p >= self.n or not len(b):
            return 0
        end = min(self.p + len(b), self.n) - 1
        d = urllib.request.urlopen(urllib.request.Request(self.url, headers={"Range": f"bytes={self.p}-{end}"})).read()
        b[:len(d)] = d
        self.p += len(d)
        return len(d)


def columns(url, cols):
    src = io.BufferedReader(RangeFile(url), 65536) if url.startswith("http") else url
    return pq.ParquetFile(src).read(columns=cols).to_pylist()


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def main(cache: Path):
    def read_at(repo, sha):
        def read(path):
            f = cache / "raw" / f"{repo}_{sha[:10]}_{path}".replace("/", "_")
            if not f.exists():
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_bytes(urllib.request.urlopen(f"https://raw.githubusercontent.com/{repo}/{sha}/{path}", timeout=60).read())
            return f.read_text(encoding="utf8", errors="replace")
        return read

    smith = {re.sub(r"\.[0-9a-f]{8}$", "", r["repo"].split("/")[-1]).replace("__", "/").lower() for r in columns(SMITH, ["repo"])}
    trained = [r for u in (GYM, REBENCH) for r in columns(u, ["instance_id", "repo"])]
    ids = {r["instance_id"].lower() for r in trained}
    repos = smith | {r["repo"].lower() for r in trained}
    base = ["instance_id", "repo", "base_commit", "patch", "problem_statement"]
    verified = columns(VERIFIED, base)
    live = columns(LIVE, base + ["created_at"])
    v_repos = {r["repo"].lower() for r in verified}
    pools = {"verified": [r for r in verified if r["instance_id"].lower() not in ids],
             "live": [r for r in live if r["repo"].lower() not in repos | v_repos]}

    rng, picked, log = random.Random(SEED), [], []
    for name, pool in pools.items():
        pool = sorted(pool, key=lambda r: r["instance_id"])
        rng.shuffle(pool)
        count, n = {}, 0
        for r in pool:
            if n == PER_SET:
                break
            if count.get(r["repo"], 0) >= MAX_PER_REPO[name]:
                continue
            try:
                t = truth(r["patch"], read_at(r["repo"], r["base_commit"]))
            except (OSError, SyntaxError) as e:
                log.append((r["instance_id"], type(e).__name__)); continue
            if not t["entities"]:  # nothing to score at function level (the authors drop these on Lite too)
                log.append((r["instance_id"], "fix edits no existing Python function")); continue
            count[r["repo"]] = count.get(r["repo"], 0) + 1
            n += 1
            picked.append({"set": name, **{k: r[k] for k in ("instance_id", "repo", "base_commit")}, "text_sha256": digest(r["problem_statement"]), "created_at": str(r.get("created_at") or ""), "truth": t})
        print(name, "pool", len(pool), "picked", n, "from", len(count), "repos")
    out = Path(__file__).with_name("issues.json")
    out.write_text(json.dumps({"seed": SEED, "sources": [VERIFIED, LIVE], "excluded": [SMITH, GYM, REBENCH],
                               "skipped": log, "issues": picked}, indent=1, ensure_ascii=False))
    print("skipped", log)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
