"""Download the third-party text this repo does not redistribute, into runs/source/ (git-ignored).

Usage: python -m phase0.restore
  issues_text.json         the 50 issue texts, from the benchmarks' own datasets, checked against the SHA-256 in issues.json
  published_rollouts.json  one published CodeScout transcript per model, used by the parity tests
"""
import json

from . import repos
from .select_issues import HF, LIVE, VERIFIED, columns, digest

ROLLOUTS = HF + "OpenHands/CodeScout_Eval_Rollouts/resolve/c8150bdfcd7589cafb1717a5e9efd151a4b41b59/data/{}/swe_bench_verified-00000-of-00001.parquet"
WANTED = {"1.7b": ("codescout_1_7b", "sphinx-doc__sphinx-11510"), "4b": ("codescout_4b", "scikit-learn__scikit-learn-25232")}


def issue_texts() -> dict[str, str]:
    want = {i["instance_id"]: i["text_sha256"] for i in repos.issues()}
    got = {r["instance_id"]: r["problem_statement"] for url in (VERIFIED, LIVE)
           for r in columns(url, ["instance_id", "problem_statement"]) if r["instance_id"] in want}
    bad = [k for k, h in want.items() if digest(got.get(k, "")) != h]
    if bad:
        raise SystemExit(f"issue text missing or changed: {bad}")
    return {k: got[k] for k in want}


def message(m) -> dict:
    out = {"role": m["role"], "content": "".join(c["text"] or "" for c in m["content"] or [])}
    if m["tool_calls"]:
        out["tool_calls"] = [{"name": c["function"]["name"], "arguments": json.loads(c["function"]["arguments"])} for c in m["tool_calls"]]
    return out


def rollouts() -> dict:
    out = {}
    for model, (name, iid) in WANTED.items():
        r = next(r for r in columns(ROLLOUTS.format(name), ["instance_id", "chat_messages", "prediction", "metrics"]) if r["instance_id"] == iid)
        out[model] = {"instance_id": iid, "messages": [message(m) for m in r["chat_messages"]["messages"]],
                      "prompt_tokens": [u["prompt_tokens"] for u in r["metrics"]["token_usages"]], "prediction": r["prediction"]}
    return out


if __name__ == "__main__":
    repos.SOURCE.mkdir(parents=True, exist_ok=True)
    for name, make in (("issues_text.json", issue_texts), ("published_rollouts.json", rollouts)):
        (repos.SOURCE / name).write_text(json.dumps(make(), indent=1, ensure_ascii=False))
        print("wrote", repos.SOURCE / name)
