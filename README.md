<div align="center">

# localscout

**Can a small model on your Mac do the code search for a coding agent?**<br>
We tested it on 50 real GitHub issues, with the pass line set in advance. It didn't pass.

[![Tests](https://github.com/Akshaysanthosh/localscout/actions/workflows/tests.yml/badge.svg)](https://github.com/Akshaysanthosh/localscout/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python 3.12](https://img.shields.io/badge/python-3.12-blue.svg)](requirements.txt)
[![Built on MLX](https://img.shields.io/badge/built%20on-MLX-orange.svg)](https://github.com/ml-explore/mlx)

[Full results](docs/phase0-results.md) · [Protocol](phase0/PROTOCOL.md) · [Raw numbers](results/main) · [Reproduce it](docs/reproduce.md)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/accuracy-dark.svg">
  <img src="assets/accuracy-light.svg" width="760" alt="File F1 on 50 issues: Claude Opus 5.5 0.95, CodeScout 1.7B 0.73, CodeScout 4B 0.68, keyword search 0.40. The pass line is 0.85.">
</picture>

</div>

## The question

Coding agents spend many turns searching a repo before they edit anything. Small open models such as [CodeScout](https://github.com/OpenHands/codescout) are trained to do just that search. If one could run on a laptop and hand its findings to Claude, Claude might use fewer tokens.

Before building that tool, we set two limits. Both had to hold:

| Limit | Needed | Result | |
|---|---|---|---|
| The local model finds the right files nearly as well as Claude | at least 90% of Claude's file F1 | 77% | **Failed** |
| Claude uses fewer tokens for the whole fix | at least 30% fewer | 52% more, on 3 issues | **Not settled** |

Failing the first limit was enough to stop, so we didn't pay for the full token test. The product was never built. This repo is the experiment.

## What we found

| Searcher | File F1 | Function F1 | Median time |
|---|---|---|---|
| Keyword search (BM25) | 0.397 | 0.221 | 0.2 s |
| CodeScout 1.7B, local | 0.730 | 0.442 | 14.1 s |
| CodeScout 4B, local | 0.677 | 0.444 | 47.3 s |
| Claude Opus 5.5 | **0.946** | **0.869** | 10.2 s |

F1 combines how many of the right files were found with how many of the named files were right. 1 is perfect.

- **Claude was already quick and cheap at this.** Its search took a median of 10 seconds and cost about 6 cents per issue. The local models were slower.
- **The 1.7B always named exactly one file.** On the 12 issues whose fix touches several files, it could never be fully right. It also trailed on single-file issues, at 0.79 against 0.98.
- **Newer issues were harder.** On SWE-bench-Live, the 1.7B reached 66% of Claude's file F1, against 88% on SWE-bench Verified.
- **The 4B was not better than the 1.7B.** The gap between them is within noise.
- **Search may be too small a share to matter.** In the 3-issue trial, Claude's separate searches used about a third as many tokens as its unaided fixes. Even a perfect helper might struggle to save 30%.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/issues-dark.svg">
  <img src="assets/issues-light.svg" width="760" alt="Outcome per issue. The 1.7B found none of the right files on 10 of 50 issues, the 4B on 13, keyword search on 28, and Claude on none.">
</picture>

## How we tested

```mermaid
graph LR
    I["50 GitHub issues<br/>with known fixes"] --> K["Keyword search"]
    I --> S["CodeScout 1.7B and 4B<br/>on a Mac, through MLX"]
    I --> C["Claude Opus 5.5<br/>read-only tools"]
    K --> F["Score against the files<br/>and functions the fix edited"]
    S --> F
    C --> F
    F --> V["Compare with limits<br/>set in advance"]
```

1. **Issues the models weren't trained on, as far as we can check.** 25 come from SWE-bench Verified and 25 from SWE-bench-Live. All are outside CodeScout's published training sets and were picked with a fixed random seed.
2. **The authors' own setup.** We used CodeScout's prompts, tools and sampling settings. Our prompts match two published transcripts token for token.
3. **A check against published answers.** On the 25 issues we share with the authors' runs, our 1.7B scored higher than theirs (0.853 against 0.733) and our 4B lower (0.813 against 0.893).
4. **Claude on the same issues.** Claude got a fresh copy of each repo with only Read, Grep and Glob, and could not see the answers.

## Check it yourself

You can recompute every accuracy figure without downloading a model or paying for anything. You need a Mac with Apple silicon and Python 3.12.

```bash
git clone https://github.com/Akshaysanthosh/localscout && cd localscout
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m phase0.accuracy main    # local models against Claude
.venv/bin/python -m phase0.report main      # scores, intervals and times
.venv/bin/python -m phase0.breakdown main   # where the gap comes from
```

To rerun the searches themselves, see [docs/reproduce.md](docs/reproduce.md).

## A part you can reuse: running model-written commands safely

CodeScout writes shell commands, and a repo can contain hostile text. [`phase0/terminal.py`](phase0/terminal.py) runs those commands without ever passing them to a shell:

- It parses each command and checks every program and flag against an allowlist.
- It resolves every path, including symlinks, and refuses anything outside the repo.
- It runs `rg`, `grep` and `find` under a macOS sandbox profile with no network and no writes.

It refused none of the commands the models wrote in this experiment. It has [tests](tests/test_terminal.py), but it has not had an outside security review.

## Limits of this result

- **50 issues, one run each.** The 95% interval for the 1.7B is 65% to 88% of Claude's score, which stays below the 90% limit.
- **The issues are public.** Claude may have seen some of the fixes in training. So may the local models.
- **One Claude model, one effort level, Python only.** Other combinations could come out differently.
- **Less context than the authors used.** We capped the local models at 40,960 tokens to fit 24 GB of memory. One 4B run overflowed.
- **The order of events rests on our word.** The limits and the main rules were written before any results, and later additions are dated in the protocol. Everything was committed at once afterwards, so git history can't prove it.

## What we'd do differently

- **Measure the possible saving first.** Checking how much of a fix goes on searching takes a handful of Claude runs. It would have warned us before we built the rest.
- **Test the strong model's speed early.** We assumed Claude's search was slow and expensive. For these issues it was neither.
- **Commit the protocol before the first run**, so anyone can verify the order.

What we'd keep: limits fixed up front, a plain keyword baseline, a check against published answers, and a 3-issue trial before paying for more.

## Repo map

| Path | What's there |
|---|---|
| [`docs/phase0-results.md`](docs/phase0-results.md) | Full results, failures and caveats |
| [`phase0/PROTOCOL.md`](phase0/PROTOCOL.md) | The rules, with the date of each addition |
| [`results/main/`](results/main) | Per-issue answers, scores, times and tokens |
| [`phase0/`](phase0) | Issue selection, search loop, scoring, Claude comparison and charts |
| [`tests/`](tests) | 107 tests, mostly for the command sandbox |
| [`docs/design.md`](docs/design.md), [`docs/roadmap.md`](docs/roadmap.md), [`docs/landscape.md`](docs/landscape.md) | The original plan, kept for the record |

## Challenge it

If you think the result is wrong, please [open an issue](https://github.com/Akshaysanthosh/localscout/issues). The most useful things to test are the full token comparison, several local searches combined into one answer, and a larger local model.

## Credits and licence

This work depends on [CodeScout](https://github.com/OpenHands/codescout) ([paper](https://arxiv.org/abs/2603.17829)), [SWE-bench Verified](https://huggingface.co/datasets/SWE-bench/SWE-bench_Verified), [SWE-bench-Live](https://huggingface.co/datasets/SWE-bench-Live/SWE-bench-Live) and [MLX](https://github.com/ml-explore/mlx). It is an independent project, not affiliated with any of them or with Anthropic.

The code is under the [MIT licence](LICENSE). CodeScout's prompts and tool definitions in `phase0/prompts/` keep their [own MIT notice](phase0/prompts/LICENSE-codescout.md). Issue texts, repo code and transcripts are not included, because they belong to other projects.
