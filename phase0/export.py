"""Copy a run's numbers into results/RUN/ so they can be checked without rerunning. Usage: python -m phase0.export RUN

Transcripts and diffs are left out: they quote source code from 50 repositories under many licences.
"""
import json
import sys

from . import repos

KEEP = ("instance_id", "set", "model", "end", "is_error", "wall_s", "tool_s", "seed", "peak_gb", "cost_usd", "tokens", "locations", "score")
TURN = ("prompt_tokens", "reused_tokens", "new_tokens", "prefill_s", "decode_s", "stop", "overflow")

if __name__ == "__main__":
    run = sys.argv[1]
    out = repos.ROOT / "results" / run
    out.mkdir(parents=True, exist_ok=True)
    for arm in sorted(p for p in (repos.ROOT / "runs" / run).iterdir() if p.is_dir()):
        rows = {}
        for issue in repos.issues():
            f = arm / f"{issue['instance_id']}.json"
            if not f.exists():
                continue
            d = json.loads(f.read_text())
            r = {k: d[k] for k in KEEP if k in d}
            if isinstance(d.get("turns"), list):
                r["turns"] = [{k: t[k] for k in TURN if k in t} for t in d["turns"]]
                r["refusals"] = len(d["refusals"])
            elif "turns" in d:
                r["n_turns"] = d["turns"]
            rows[issue["instance_id"]] = r
        (out / f"{arm.name}.json").write_text("{\n" + ",\n".join(f"{json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}" for k, v in rows.items()) + "\n}\n")
        print(arm.name, len(rows))
