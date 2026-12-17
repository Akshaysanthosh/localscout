"""The accuracy limit: local models against Claude's own search. Usage: python -m phase0.accuracy RUN"""
import collections
import statistics as st
import sys

from .report import ci, load

if __name__ == "__main__":
    run = sys.argv[1]
    R = {m: load(run, m) for m in ("claude_search", "1.7b", "4b", "keyword")}
    C = R["claude_search"]
    mean = lambda m, k, part: st.mean(r["score"][k] for r in R[m].values() if part in ("all", r["set"]))
    for part in ("all", "verified", "live"):
        ids = [i for i in C if part in ("all", C[i]["set"])]
        for m, rows in R.items():
            print(f"{part:9}{m:14} n={len(ids)} file {ci([rows[i]['score']['file_f1'] for i in ids])} "
                  f"func {ci([rows[i]['score']['func_f1'] for i in ids])} P/R {mean(m, 'file_p', part):.2f}/{mean(m, 'file_r', part):.2f}")
        for m in ("1.7b", "4b"):
            d = [R[m][i]["score"]["file_f1"] - C[i]["score"]["file_f1"] for i in ids]
            c = mean("claude_search", "file_f1", part)
            print(f"{part:9}{m} minus claude, paired: {ci(d)} | ratio {mean(m, 'file_f1', part) / c:.3f} | limit relative {.9 * c:.3f}, points {c - .1:.3f} "
                  f"| better/same/worse {sum(x > 1e-9 for x in d)}/{sum(abs(x) < 1e-9 for x in d)}/{sum(x < -1e-9 for x in d)}")
    x = list(C.values())
    w = sorted(r["wall_s"] for r in x)
    print("claude search: ends", dict(collections.Counter(r["end"] for r in x)), "errors", sum(r["is_error"] for r in x),
          "unparsed", sum(r["locations"] is None for r in x), "empty", sum(r["locations"] == [] for r in x),
          f"| tokens total {sum(r['tokens']['total'] for r in x):,} median {st.median(r['tokens']['total'] for r in x):,.0f}",
          f"| ${sum(r['cost_usd'] or 0 for r in x):.2f} | s median {st.median(w):.1f} mean {st.mean(w):.1f} max {w[-1]:.0f}")
