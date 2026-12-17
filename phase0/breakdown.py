"""Where the gap to Claude comes from, and the 3-issue token trial. Usage: python -m phase0.breakdown RUN

Written after the results were known. It explains the verdict and is not part of it.
"""
import collections
import json
import random
import statistics as st
import sys

from . import repos
from .report import load

ARMS = ("claude_search", "1.7b", "4b", "keyword")

if __name__ == "__main__":
    run = sys.argv[1]
    I = {i["instance_id"]: i for i in repos.issues()}
    R = {m: load(run, m) for m in ARMS}
    f1 = lambda m, i: R[m][i]["score"]["file_f1"]

    print("Share of Claude's file F1, 95% bootstrap over issues")
    rng = random.Random(0)
    for m in ("1.7b", "4b"):
        q = []
        for _ in range(10_000):
            s = rng.choices(list(I), k=len(I))
            q.append(sum(f1(m, i) for i in s) / sum(f1("claude_search", i) for i in s))
        q.sort()
        print(f"  {m:14} [{q[250]:.2f}, {q[9750]:.2f}]  resamples reaching 0.90: {sum(x >= .9 for x in q) / len(q):.1%}")

    print("File F1 by how many files the real fix edits")
    for label, ids in (("one file", [i for i in I if len(I[i]["truth"]["files"]) == 1]), ("two or more", [i for i in I if len(I[i]["truth"]["files"]) > 1])):
        print(f"  {label:12} n={len(ids):2} ", "  ".join(f"{m} {st.mean(f1(m, i) for i in ids):.3f}" for m in ARMS))

    print("Answers")
    for m in ARMS:
        n = collections.Counter(len({l["file"] for l in r["locations"] or []}) for r in R[m].values())
        print(f"  {m:14} files named {dict(sorted(n.items()))}  exactly right {sum(f1(m, i) > .999 for i in I)}  none right {sum(f1(m, i) == 0 for i in I)}")

    print("Token trial")
    A, B = (json.loads((repos.ROOT / "results" / run / f"claude_{a}.json").read_text()) for a in ("fix_alone", "fix_local"))
    for i in A:
        a, b = A[i]["tokens"]["total"], B[i]["tokens"]["total"]
        print(f"  {i:34} {a:9,} {b:9,} {b / a - 1:+.0%}")
    tot = lambda X, k: sum(k(x) for x in X.values())
    a, b = tot(A, lambda x: x["tokens"]["total"]), tot(B, lambda x: x["tokens"]["total"])
    s = sum(R["claude_search"][i]["tokens"]["total"] for i in A)
    print(f"  {'total':34} {a:9,} {b:9,} {b / a - 1:+.0%}  cost ${tot(A, lambda x: x['cost_usd']):.2f} -> ${tot(B, lambda x: x['cost_usd']):.2f}"
          f"  search alone = {s:,} ({s / a:.0%} of the unaided fixes)")
