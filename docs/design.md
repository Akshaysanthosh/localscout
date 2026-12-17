# Design

> **Not built.** Phase 0 failed, so this stayed a proposal. Two details below turned out to be wrong: the authors' published runs used a
> 6-turn prompt with up to 15 iterations, not 4 turns, and allowed up to 132K tokens of context, not 32K. Our test followed the published
> runs, with a 40,960-token cap. See the [results](phase0-results.md).

Everything here is a proposal until the phase 0 test passes.

## Flow

1. The coding agent calls one MCP tool: `find_code(question, repo_path)`.
2. A small model runs read-only searches (`rg`, `find`, file reads) for a few turns.
3. It returns a short list of files, functions and line ranges, with no long explanation.
4. The agent reads only those ranges.

## Parts

| Part | Job |
|---|---|
| MCP server | Exposes `find_code` to Claude Code, Codex, Cursor and others |
| Search loop | Runs the model, executes its tool calls, enforces turn and time limits |
| Tool sandbox | Allows a fixed set of read-only operations inside the repo |
| Model runtime | MLX, with kvbranch for parallel search paths |
| Eval harness | Measures accuracy, time and tokens against baselines |

## Model

Start with CodeScout, which is Apache 2.0 at 1.7B. It expects the OpenHands-Bash scaffold: a `Terminal` tool, a `LocalizationFinish` tool, 32K tokens of context and at most 4 turns. We reproduce that scaffold first, because changing it could lower accuracy.

The 4B model is much more accurate than the 1.7B (see [landscape](landscape.md)), so we test both.

## Parallel search with kvbranch

Fork several search paths from one shared prompt, run them together and merge the results. kvbranch stores the shared part once. **Open question:** does merging several small-model searches beat one longer search? Phase 2 measures it.

## Safety

The model writes shell commands, and repo text can contain hostile instructions. So:

- Parse commands into an allowlist. Never pass model output to a shell.
- Refuse paths outside the repo, including through symlinks.
- No network access and no writes.

## Known limits

- CodeScout was trained and evaluated only on Python repos. Other languages need their own test.
- A strong agent may ignore the results or repeat the search itself, which would erase the savings.
