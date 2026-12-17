"""Claude alone vs Claude with localscout's results, through the `claude` CLI. SPENDS CLAUDE USAGE.

Usage: python -m phase0.claude_arm RUN_NAME --local 4b --model MODEL [--only id,id] [--arms a,b] --spend
Without --spend it only prints what it would do.

Arms, interleaved per issue in rotating order:
  search      find the code to change, change nothing          -> Claude's own file/function F1
  fix_alone   fix the issue                                    -> whole-task tokens
  fix_local   fix the issue, given the local model's locations -> whole-task tokens

Each run gets a fresh copy of the repo outside this project (so issues.json and its answers are out of reach),
no shell, no web, no MCP, no user settings, and file tools confined to the copy.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from . import repos, score

ARMS = ("search", "fix_alone", "fix_local")
FIX = "Fix the following issue in the Python repository in the current directory. Edit the source files directly. " \
      "You cannot run code. Do not write tests. Stop when the fix is complete.\n\n<issue>\n{issue}\n</issue>"
SEARCH = "Find the code that must be changed to fix the following issue in the Python repository in the current " \
         "directory. Do not change anything. List only existing non-test files and functions that need edits.\n\n" \
         "<issue>\n{issue}\n</issue>\n\nEnd with a JSON array in a ```json block, one object per location: " \
         '{{"file": "path/from/repo/root.py", "class_name": "Name or null", "function_name": "name or null"}}'
HINT = "\n\nA code-search tool already searched this repository and suggests these locations. They may be incomplete " \
       "or wrong:\n{found}"


def prompt(arm, issue, local):
    if arm == "search":
        return SEARCH.format(issue=issue["problem_statement"])
    p = FIX.format(issue=issue["problem_statement"])
    if arm == "fix_local":
        rows = [l["file"] + "".join(f" {x}" for x in [".".join(filter(None, (l.get("class_name"), l.get("function_name"))))] if x)
                for l in local["locations"] or []]
        p += HINT.format(found="\n".join(f"- {r}" for r in rows) or "(nothing found)")
    return p


def command(arm, model, budget):
    tools = "Read,Grep,Glob" + ("" if arm == "search" else ",Edit,Write")
    return ["claude", "-p", "--model", model, "--effort", "medium", "--safe-mode", "--restricted", "--strict-mcp-config", "--tools", tools,
            "--permission-mode", "acceptEdits", "--no-session-persistence", "--max-budget-usd", str(budget),
            "--output-format", "stream-json", "--verbose"]


def locations(text):
    blocks = re.findall(r"```json\s*(.*?)```", text or "", re.S)
    try:
        return [{**l, "file": l["file"].removeprefix("./")} for l in json.loads(blocks[-1])]
    except (IndexError, ValueError, TypeError, KeyError, AttributeError):
        return None


def tokens(result):
    """Sum over every model the CLI used, side calls included."""
    t = dict.fromkeys(("input", "cache_read", "cache_write", "output"), 0)
    for u in (result.get("modelUsage") or {}).values():
        t["input"] += u.get("inputTokens", 0); t["cache_read"] += u.get("cacheReadInputTokens", 0)
        t["cache_write"] += u.get("cacheCreationInputTokens", 0); t["output"] += u.get("outputTokens", 0)
    return {**t, "total": sum(t.values())}


def run(arm, issue, local, model, budget, timeout=1200):
    with tempfile.TemporaryDirectory(prefix="ls-") as d:
        work = Path(d) / "repo"
        shutil.copytree(repos.path(issue), work, symlinks=True)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ANTHROPIC"))}
        t0 = time.perf_counter()
        try:
            p = subprocess.run(command(arm, model, budget), input=prompt(arm, issue, local), cwd=work, env=env,
                               capture_output=True, text=True, timeout=timeout)
            out, err = p.stdout, p.stderr[-2000:]
        except subprocess.TimeoutExpired as e:
            out, err = (e.stdout or b"").decode(errors="replace"), "timeout"
        wall = time.perf_counter() - t0
        events = [json.loads(l) for l in out.splitlines() if l.startswith("{")]
        result = next((e for e in events if e.get("type") == "result"), {})
        git = lambda *a: subprocess.run(["git", "-C", str(work), "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false", *a],
                                        capture_output=True, text=True).stdout
        git("add", "-AN")
        diff, names = git("diff"), git("diff", "--name-only").split()
    locs = locations(result.get("result")) if arm == "search" else [{"file": n} for n in names]
    return {"instance_id": issue["instance_id"], "set": issue["set"], "arm": arm, "model": model,
            "end": result.get("subtype", "no_result"), "is_error": result.get("is_error", True), "error": err,
            "wall_s": wall, "turns": result.get("num_turns"), "tokens": tokens(result), "cost_usd": result.get("total_cost_usd"),
            "locations": locs, "score": score.score(locs, issue["truth"]), "diff": diff, "events": events}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run"); ap.add_argument("--local", required=True); ap.add_argument("--model", required=True)
    ap.add_argument("--only"); ap.add_argument("--arms", default=",".join(ARMS))
    ap.add_argument("--budget", type=float, default=3.0, help="cap per run, USD at API prices")
    ap.add_argument("--spend", action="store_true")
    a = ap.parse_args()
    arms, root = a.arms.split(","), repos.ROOT / "runs" / a.run
    todo = [i for i in repos.issues(text=True) if not a.only or i["instance_id"] in a.only.split(",")]
    for k, issue in enumerate(todo):
        local = json.loads((root / a.local / f"{issue['instance_id']}.json").read_text())
        for arm in arms[k % len(arms):] + arms[:k % len(arms)]:
            f = root / f"claude_{arm}" / f"{issue['instance_id']}.json"
            if f.exists():
                continue
            if not a.spend:
                print("would run", arm, issue["instance_id"], len(prompt(arm, issue, local)), "prompt chars")
                continue
            r = run(arm, issue, local, a.model, a.budget)
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(json.dumps(r, indent=1, ensure_ascii=False))
            print(f"{k + 1:3} {issue['instance_id']:46} {arm:10} file {r['score']['file_f1']:.2f} "
                  f"{r['tokens']['total']:8} tok ${r['cost_usd'] or 0:.2f} {r['wall_s']:5.0f}s {r['end']}", flush=True)


if __name__ == "__main__":
    main()
