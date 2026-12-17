"""Summarise a run. Usage: python -m phase0.report RUN"""
import collections
import json
import statistics as st
import sys

from . import repos, score


def load(run, name):
    """One arm's records by issue: the raw run if it is here, otherwise the published results."""
    raw = repos.ROOT / "runs" / run / name
    if raw.exists():
        return {i["instance_id"]: json.loads((raw / f"{i['instance_id']}.json").read_text()) for i in repos.issues()}
    return json.loads((repos.ROOT / "results" / run / f"{name}.json").read_text())


def ci(xs):
    return "{:.3f} [{:.2f}, {:.2f}]".format(*score.mean_ci(xs))


if __name__ == "__main__":
    run = sys.argv[1]
    R = {m: load(run, m) for m in ("keyword", "1.7b", "4b")}
    for part in ("all", "verified", "live"):
        for m, rows in R.items():
            x = [r for r in rows.values() if part in ("all", r["set"])]
            strict = [r["score"] if len(r.get("turns", [])) <= 4 else dict.fromkeys(r["score"], 0.0) for r in x]
            w = sorted(r["wall_s"] for r in x)
            print(f"{part:9}{m:8} n={len(x)} file {ci([r['score']['file_f1'] for r in x])} func {ci([r['score']['func_f1'] for r in x])} "
                  f"| turn<=4 {st.mean(s['file_f1'] for s in strict):.3f}/{st.mean(s['func_f1'] for s in strict):.3f} "
                  f"| s median {st.median(w):.1f} mean {st.mean(w):.1f} max {w[-1]:.0f}")
    for m in ("1.7b", "4b"):
        x = list(R[m].values())
        print(m, "ends", dict(collections.Counter(r["end"] for r in x)), "turns", dict(sorted(collections.Counter(len(r["turns"]) for r in x).items())),
              "peak GB %.1f" % max(r["peak_gb"] for r in x), "refusals", sum(r["refusals"] if isinstance(r["refusals"], int) else len(r["refusals"]) for r in x),
              "file P/R %.2f/%.2f" % tuple(st.mean(r["score"][k] for r in x) for k in ("file_p", "file_r")),
              "local tokens mean: prompt %.0f" % st.mean(sum(t["prompt_tokens"] for t in r["turns"]) for r in x))
    for part in ("all", "verified", "live"):
        d = [R["1.7b"][i]["score"]["file_f1"] - R["4b"][i]["score"]["file_f1"] for i in R["4b"] if part in ("all", R["4b"][i]["set"])]
        print("1.7b minus 4b, paired file F1,", part, ci(d))
