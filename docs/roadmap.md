# Roadmap

> **Outcome, 2026-12-17:** phase 0 failed its accuracy limit, so the project stopped here. Phases 1 to 3 were not started.
> See the [results](phase0-results.md). The plan below is unchanged.

## Phase 0: is it worth building?

Run about 50 real GitHub issues with known fixes through:

1. Plain keyword search
2. CodeScout 1.7B
3. CodeScout 4B
4. A Claude search agent

Measure file F1, function F1, wall-clock time, and Claude tokens for the whole task.

**Continue if** a local model gets within about 10% of Claude's file accuracy **and** the full task uses at least 30% fewer Claude tokens. These thresholds are our own choice, set before testing. If it fails, stop or rethink.

Use issues that are not in CodeScout's training data (SWE-smith and SWE-Gym).

## Phase 1: usable tool

- [ ] Read-only search loop with the command allowlist
- [ ] MCP server and one-command install
- [ ] Tested in Claude Code, then one other agent
- [ ] Side-by-side demo video with token and time counters

## Phase 2: speed

- [ ] Parallel search paths on kvbranch
- [ ] Prompt reuse between questions about the same repo
- [ ] Published benchmark with scripts anyone can rerun

## Phase 3: a better model

- [ ] Reinforcement learning on a rented GPU, rewarding accuracy and fewer steps
- [ ] More languages than Python
- [ ] Release weights, data recipe and training code

GPU cost is not estimated yet. Agree a budget before starting this phase.
