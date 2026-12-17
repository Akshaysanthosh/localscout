# Reproduce it

Everything runs from the project root, on a Mac with Apple silicon. The command sandbox is macOS-only.

| What | Needs | Cost |
|---|---|---|
| Recompute the accuracy figures and charts | This repo | Free |
| Rerun the local searches | 24 GB of memory, about 13 GB of disk | Free; our run took about an hour |
| Rerun the Claude comparison | The `claude` CLI, signed in | About $3.23 for the searches and $21 more for all the fixes, at API prices |

## Setup

```bash
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m pytest -q tests
```

Always pass the `tests` folder to pytest. Without it, pytest also collects tests from the downloaded repos.

## Recompute from the published numbers

```bash
.venv/bin/python -m phase0.report main      # scores, intervals and times for the local models
.venv/bin/python -m phase0.accuracy main    # the accuracy limit
.venv/bin/python -m phase0.breakdown main   # where the gap comes from, and the token trial
.venv/bin/python -m phase0.compare main     # next to the authors' published answers
.venv/bin/python -m phase0.charts main      # redraw assets/
```

These read `results/main/`. If `runs/main/` exists, they use that instead.

## Rerun the local searches

```bash
scripts/fetch_model.sh OpenHands/CodeScout-1.7B
scripts/fetch_model.sh OpenHands/CodeScout-4B
.venv/bin/python -m phase0.restore          # issue texts and two published transcripts
.venv/bin/python -m phase0.repos            # 50 repos, 1.6 GB
.venv/bin/python -m phase0.run myrun
```

We used model revisions `0c672a0` (1.7B) and `eb23304` (4B). The script downloads the latest revision and prints which one it got.

Finished issues are skipped, so you can stop and restart. With the same seed, results can still differ slightly between MLX versions or machines. The report scripts expect all 50 issues and both models.

## Rerun the Claude comparison

> [!WARNING]
> This uses your Claude plan or API credit.

Without `--spend`, the script only lists what it would do.

```bash
.venv/bin/python -m phase0.claude_arm myrun --local 1.7b --model claude-opus-5-5 --arms search --spend
.venv/bin/python -m phase0.claude_arm myrun --local 1.7b --model claude-opus-5-5 --arms fix_alone,fix_local --spend
```

The second command is the full token test we did not run. It is capped at $3 per fix.

## How the issues were chosen

`phase0/select_issues.py` wrote `phase0/issues.json` with seed 20261217. Rerunning it also needs a clone of the [CodeScout repo](https://github.com/OpenHands/codescout) in `runs/ref/codescout`, for the list of SWE-smith repos to exclude.
