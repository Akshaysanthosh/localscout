# Phase 0 protocol

Written 2026-12-17, before any result existed. The pass/fail limits are the ones in `docs/roadmap.md`.

**Issues.** 50, seed 20261217, in `issues.json`: 25 from SWE-bench Verified, 25 from SWE-bench-Live (one per repo).
An issue is skipped only if its fix edits no existing Python function.

**Scoring.** Exact match against files and functions edited by the real fix. F1 averaged over issues.
No answer, a crash or a context overflow scores 0 and stays in the average.

**Local models.** Authors' prompts, tools and decoding. Full precision. One run per issue, seed 0.
Main score: up to 15 iterations, as published. Also reported: score if only answers given by turn 4 count.

**Keyword baseline.** BM25 over identifiers, top 1 file and its top function. No tuning on these issues.

**Verdict.** Continue only if both hold:
1. The better local model's file F1 is at least 90% of Claude's on the same 50 issues. We read "within about 10%"
   as relative. If the 10-percentage-point reading gives a different answer, the report says so.
2. Claude with localscout's results uses at least 30% fewer Claude tokens over the whole task than Claude alone.

**Known weaknesses, stated up front.** 50 issues give wide intervals. SWE-bench Verified issues are old and public, so all
models may have seen them. Each set is also reported separately.

## Claude comparison (added 2026-12-17, after the 5-issue pilot and before the 50-issue results)

Script: `claude_arm.py`. Three runs per issue, interleaved: `search` (gives Claude's file F1), `fix_alone`, `fix_local`.
`fix_local` gets the locations from whichever local model has the higher file F1 over the 50 issues.

- **Token measure for the 30% limit:** every token Claude processes over the task (uncached input + cache reads +
  cache writes + output), summed over issues, `fix_local` against `fix_alone`. Cost at API prices is reported next to it,
  because cache reads are far cheaper than the rest.
- Claude cannot run code, so fixes are not tested. We report whether each fix touches the right files, to catch savings
  that come from worse work. This is weaker than running the tests.
- Failed, capped or timed-out runs are reported. Their tokens count.
- The local search's own time is added to the `fix_local` time.

Settings fixed 2026-12-17, after the local results and before any Claude run: the hints come from CodeScout 1.7B (file F1
0.730 against 0.677 for the 4B). Claude runs at `--effort medium`, one run per arm per issue.
