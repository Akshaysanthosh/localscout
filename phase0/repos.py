"""Fetch each issue's repo at its base commit only (depth 1), so no later fix is in the history."""
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).parent.parent
ISSUES = ROOT / "phase0" / "issues.json"
SOURCE = ROOT / "runs" / "source"  # third-party text, written by restore.py, never committed


def issues(text=False) -> list[dict]:
    """The 50 issues. text=True adds each issue's text, which is downloaded, not stored in this repo."""
    rows = json.loads(ISSUES.read_text())["issues"]
    if text:
        f = SOURCE / "issues_text.json"
        if not f.exists():
            raise SystemExit("Issue texts are not in this repo. Run: python -m phase0.restore")
        texts = json.loads(f.read_text())
        rows = [{**r, "problem_statement": texts[r["instance_id"]]} for r in rows]
    return rows


def path(issue) -> Path:
    return ROOT / "runs" / "repos" / issue["instance_id"]


def shown_root(issue) -> str:
    """The directory the model is told about, in the authors' naming style."""
    return f"/tmp/testbed/0a1b2c3d/{issue['repo'].replace('/', '_')}_{issue['instance_id']}"


def fetch(issue):
    p, sha = path(issue), issue["base_commit"]
    git = lambda *a: subprocess.run(["git", "-C", str(p), "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false",
                                     "-c", "filter.lfs.smudge=", "-c", "filter.lfs.required=false", *a],
                                    check=True, capture_output=True, text=True).stdout.strip()
    if (p / ".git").exists() and (p / ".done").exists():
        return
    p.mkdir(parents=True, exist_ok=True)
    git("init", "-q")
    git("fetch", "-q", "--depth", "1", f"https://github.com/{issue['repo']}.git", sha)
    git("checkout", "-q", "--force", "FETCH_HEAD")
    assert git("rev-parse", "HEAD") == sha
    (p / ".git" / "info" / "exclude").write_text(".done\n")
    (p / ".done").touch()


if __name__ == "__main__":
    for k, i in enumerate(issues(), 1):
        fetch(i)
        print(k, i["instance_id"], flush=True)
