"""Save the authors' published answers for our SWE-bench Verified issues, to check our setup against."""
import json

from . import repos
from .select_issues import HF, columns

URL = HF + "OpenHands/CodeScout_Eval_Rollouts/resolve/c8150bdfcd7589cafb1717a5e9efd151a4b41b59/data/{}/swe_bench_verified-00000-of-00001.parquet"
NAMES = {"1.7b": "codescout_1_7b", "4b": "codescout_4b", "sonnet-4.5": "claude_sonnet_4_5_with_reminder"}

if __name__ == "__main__":
    ids = {i["instance_id"] for i in repos.issues() if i["set"] == "verified"}
    out = {}
    for k, name in NAMES.items():
        rows = columns(URL.format(name), ["instance_id", "prediction", "metrics"])
        out[k] = {r["instance_id"]: {"files": r["prediction"]["files"] or [], "entities": r["prediction"]["entities"] or [],
                                     "turns": len(r["metrics"]["token_usages"]),
                                     "prompt_tokens": [u["prompt_tokens"] for u in r["metrics"]["token_usages"]]}
                  for r in rows if r["instance_id"] in ids}
        print(k, len(rows), "rows,", len(out[k]), "of", len(ids), "ours")
    (repos.ROOT / "phase0" / "published.json").write_text(json.dumps(out, indent=1))
