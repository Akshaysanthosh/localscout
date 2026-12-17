"""Run the local searchers on the saved issues. One JSON per (run, searcher, issue); finished ones are skipped.

Usage: python -m phase0.run RUN_NAME [--only id,id] [--models 1.7b,4b] [--seed 0]
Searchers are interleaved issue by issue, in alternating order, because laptop timing drifts.
"""
import argparse
import json
import time

import mlx.core as mx

from . import agent, baseline, repos, score


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run"); ap.add_argument("--only"); ap.add_argument("--models", default="1.7b,4b")
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    out = repos.ROOT / "runs" / a.run
    models = {m: agent.Model(m) for m in a.models.split(",")}
    todo = [i for i in repos.issues(text=True) if not a.only or i["instance_id"] in a.only.split(",")]
    for k, issue in enumerate(todo):
        names = ["keyword", *models]
        for name in names if k % 2 == 0 else names[::-1]:
            f = out / name / f"{issue['instance_id']}.json"
            if f.exists():
                continue
            t0, repo = time.perf_counter(), str(repos.path(issue))
            if name == "keyword":
                r = baseline.search(issue["problem_statement"], repo)
            else:
                mx.reset_peak_memory()
                r = agent.search(models[name], issue["problem_statement"], repo, repos.shown_root(issue),
                                 agent.seed_for(issue["instance_id"], a.seed))
                r["peak_gb"] = mx.get_peak_memory() / 1e9
            r["wall_s"] = time.perf_counter() - t0
            r = {"instance_id": issue["instance_id"], "set": issue["set"], **r, "score": score.score(r["locations"], issue["truth"])}
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(json.dumps(r, indent=1, ensure_ascii=False))
            print(f"{k + 1:3} {issue['instance_id']:46} {name:8} file {r['score']['file_f1']:.2f} func {r['score']['func_f1']:.2f} "
                  f"{r['wall_s']:6.1f}s {r.get('end', '')} {len(r.get('turns', []))} turns", flush=True)


if __name__ == "__main__":
    main()
