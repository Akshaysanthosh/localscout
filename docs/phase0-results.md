# Phase 0 results

Run on 2026-12-17.

## Verdict: stop or rethink

Phase 0 needed both limits in `roadmap.md` to pass. The first one failed, so the product should not be built as designed.

| Limit | Needed | Result | |
|---|---|---|---|
| Local model's file F1 close to Claude's | at least 0.851 (90% of Claude's 0.946) | 0.730 (77% of Claude's) | **Failed** |
| Claude tokens for the whole task | at least 30% fewer | 52% more, on 3 issues only | **Not settled** |

- Reading "within about 10%" as percentage points gives a bar of 0.846, and the same answer.
- The token test was not run on all 50 issues. Once accuracy had failed, it could not change the verdict.

## Accuracy

50 issues, one run each. Brackets are 95% bootstrap intervals.

| Searcher | File F1 | Function F1 | File F1, Verified (25) | File F1, Live (25) |
|---|---|---|---|---|
| Keyword search | 0.397 [0.27, 0.52] | 0.221 [0.12, 0.33] | 0.347 | 0.447 |
| CodeScout 1.7B | 0.730 [0.62, 0.83] | 0.442 [0.32, 0.57] | 0.853 | 0.607 |
| CodeScout 4B | 0.677 [0.56, 0.79] | 0.444 [0.32, 0.57] | 0.813 | 0.540 |
| Claude Opus 5.5 | 0.946 [0.91, 0.98] | 0.869 [0.80, 0.93] | 0.973 | 0.919 |

- **Against Claude, issue by issue:** the 1.7B's file F1 is 0.216 lower [0.11, 0.33]. It did better on 2 issues, the same on 31
  and worse on 17.
- **Complete misses:** the 1.7B found none of the right files on 10 of 50 issues. Claude had no complete misses.
- **The weak spot is the newer Live set.** The 1.7B reached 66% of Claude's file F1 there, against 88% on Verified.
- **Share of Claude's score:** the 95% interval for the 1.7B is 65% to 88%, which stays below the 90% limit.
- **1.7B against 4B:** the difference is within noise (+0.053 [-0.05, 0.15]).
- **Counting only answers given by turn 4:** the 1.7B is unchanged, because it always finished in exactly 4 turns. The 4B drops
  to 0.423 file F1 and 0.291 function F1.

### Where the gap comes from

We worked this out after seeing the results. It explains the verdict and is not part of it.

| File F1 by size of the real fix | Issues | CodeScout 1.7B | CodeScout 4B | Claude |
|---|---|---|---|---|
| One file | 38 | 0.789 | 0.728 | 0.982 |
| Two or more files | 12 | 0.542 | 0.514 | 0.831 |

- **The 1.7B named exactly one file on all 50 issues**, so it could never be fully right on the 12 larger fixes. The 4B named one file
  on 46 issues, and Claude named one on 40.
- **That is only part of the gap.** The local models also trailed on single-file fixes.

## Time and tokens for the search step

| Searcher | Median time | Mean | Slowest | Claude tokens, 50 issues | Cost at API prices |
|---|---|---|---|---|---|
| Keyword search | 0.2 s | 0.3 s | 1 s | 0 | $0 |
| CodeScout 1.7B | 14.1 s | 15.9 s | 33 s | 0 | $0 |
| CodeScout 4B | 47.3 s | 59.3 s | 166 s | 0 | $0 |
| Claude Opus 5.5 | 10.2 s | 12.2 s | 36 s | 1,373,835 (median 20,350) | $3.23 |

Claude's own search was quicker than either local model, and cost about 6 cents an issue. The local times are approximate: memory
was tight and the Mac was swapping (up to 7.8 GB). Local and Claude runs were not interleaved with each other.

## Tokens for the whole task: 3 issues only

Claude fixed each issue alone, then again with the 1.7B's locations in the prompt. Tokens include cache reads.

| Issue | 1.7B file F1 | Claude alone | With hints | Change |
|---|---|---|---|---|
| `django__django-13837` | 1.00 | 21,896 | 22,065 | +1% |
| `sissbruecker__linkding-984` | 0.00 | 83,991 | 151,549 | +80% |
| `instructlab__instructlab-3045` | 0.67 | 161,572 | 232,039 | +44% |
| **Total** | | **267,459** | **405,653** | **+52%** |

- Cost went from $0.55 to $0.69 (+25%). Claude's time went from 120 s to 136 s, before adding the local search.
- All six fixes changed the right non-test Python files. The fixes were not tested.
- With one run per arm on 3 issues, these numbers can't settle the 30% limit. They only show no sign of a saving.
- Claude's separate search runs on these issues used 85,543 tokens, about 32% of what the unaided fixes used. That is a rough
  ceiling on what a perfect search tool could save, so 30% would be hard to reach even with better hints.

## Failures

- **4B:** one context overflow (`sympy__sympy-18189`), scored 0. Scoring it as fully correct would give 0.697, still a fail.
- **1.7B:** all 50 runs finished.
- **Claude:** all 50 searches and all 6 fix runs finished, with no unreadable answers.
- **Command allowlist:** no model command was refused.

## Is it a setup mistake?

We found no sign of one. Our prompts match two published transcripts token for token. In the 5-issue pilot, first prompts were within 6 tokens of the authors', and turn counts were similar.
File F1 on our 25 Verified issues, next to the answers the authors published for the same issues:

| Model | Ours | Published |
|---|---|---|
| CodeScout 1.7B | 0.853 | 0.733 |
| CodeScout 4B | 0.813 | 0.893 |

Our 1.7B run scored higher than the published one, and our 4B run lower. The published 4B score would pass on Verified alone (92%
of Claude's). To pass on all 50, that 4B would also need about 0.81 on Live, where ours scored 0.540.

## What these results can't tell us

- **Proof of the order of events:** the limits and the main rules were written before any results, but everything was committed to git
  at once afterwards. The history can't prove the order.
- **Memory of the fixes:** every issue is public, and the Live ones date from July 2024 to April 2025. Claude may have seen some
  fixes in training, which would inflate its score. The same could be true of the local models.
- **Shorter context:** we capped the local models at 40,960 tokens, while the authors allowed up to 132K. This affected at least the
  one overflow.
- **One run each:** neither the local models nor Claude were repeated, so run-to-run variation is not measured.
- **Python only**, and one Claude model at one effort level (medium). A weaker or pricier main agent could give a different answer.
- **Exact matching:** a searcher that picks a different but valid place for the fix is marked wrong.

## If we rethink

These are ideas, not results:

- **Parallel searches** (the kvbranch idea) could raise accuracy by combining several attempts. It can be tested locally with no
  Claude usage, but it must close a gap of at least 0.12, and it does nothing about the 32% ceiling.
- **A different goal**, such as private or offline search, would not depend on saving Claude tokens. It needs its own limits, set
  before testing.

## How it was run

- **Machine:** M4 Pro, 24 GB, macOS. mlx 0.32.5, mlx-lm 0.32.2.
- **Local models:** `OpenHands/CodeScout-1.7B` and `OpenHands/CodeScout-4B`, full precision, the authors' prompts and sampling
  settings, up to 15 iterations. Peak memory was 19.8 GB and 20.7 GB.
- **Claude:** `claude-opus-5-5` through the `claude` CLI, medium effort, with only Read, Grep and Glob (plus Edit and Write for fixes).
  Total usage was $4.47 at API prices.
- **Issues:** `phase0/issues.json`, seed 20261217, 25 from SWE-bench Verified and 25 from SWE-bench-Live.
- **Rules:** `phase0/PROTOCOL.md`. The limits were not changed. The choice of hint model and Claude's effort level were fixed after
  the local results and before any Claude run. Skipping the full token test was decided after the 3-issue trial and before the other
  47 searches.
- **Published numbers:** `results/main/` has every answer, score, time and token count. Transcripts and diffs are left out, because they
  quote source code from 50 other projects.
- **Rerunning it:** see [reproduce.md](reproduce.md).

```bash
.venv/bin/python -m phase0.report main     # local models and keyword search
.venv/bin/python -m phase0.accuracy main   # comparison with Claude
.venv/bin/python -m phase0.breakdown main  # where the gap comes from, and the token trial
.venv/bin/python -m phase0.compare main    # comparison with the published answers
```
