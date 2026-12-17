"""Our runs next to the authors' published answers on the same issues. Usage: python -m phase0.compare RUN"""
import json
import sys

from . import repos, score
from .report import load

if __name__ == "__main__":
    pub = json.loads((repos.ROOT / "phase0" / "published.json").read_text())
    for m in ("1.7b", "4b"):
        ours, theirs, runs = [], [], load(sys.argv[1], m)
        for i in repos.issues():
            p = pub[m].get(i["instance_id"])
            if not p:
                continue
            r, t = runs[i["instance_id"]], i["truth"]
            a = (r["score"]["file_f1"], r["score"]["func_f1"])
            b = tuple(score.prf(set(p[k]), set(t[k]))[2] for k in ("files", "entities"))
            ours.append(a); theirs.append(b)
            first = (r["turns"][0]["prompt_tokens"], p["prompt_tokens"][0])
            print(f"{m:5}{i['instance_id']:36} ours {a[0]:.2f}/{a[1]:.2f} published {b[0]:.2f}/{b[1]:.2f} "
                  f"turns {len(r['turns'])}/{p['turns']} first prompt {first[0]}/{first[1]}")
        avg = lambda xs, k: sum(x[k] for x in xs) / len(xs)
        print(f"{m} n={len(ours)} mean file/func F1: ours {avg(ours, 0):.3f}/{avg(ours, 1):.3f}, "
              f"published {avg(theirs, 0):.3f}/{avg(theirs, 1):.3f}\n")
