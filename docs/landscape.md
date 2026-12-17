# Landscape

> Written before the test. We have since run CodeScout 1.7B and 4B: see the [results](phase0-results.md).

Checked 2026-12-17 through web searches and model pages. We have not run any of these, and all numbers are the authors' own.

| Project | Open? | Notes |
|---|---|---|
| [SWE-grep](https://www.morphllm.com/agentic-search) (Cognition) | No | Reported as available only inside Windsurf. Source is a competitor's page |
| [WarpGrep](https://www.ycombinator.com/launches/Ovu-warpgrep-a-20x-faster-subagent-to-grep-for-code) (Morph) | No open weights found | Paid, usable through MCP |
| [CodeScout](https://huggingface.co/OpenHands/CodeScout-1.7B) | Yes | 1.7B, 4B, 14B. [Code](https://github.com/OpenHands/codescout), [paper](https://arxiv.org/abs/2603.17829) |
| [CodeGrep](https://arxiv.org/html/2608.05886) | Paper says yes, download not checked | 14B. Reports 19% fewer tokens and +1.2 points resolve rate |
| [Small Agents with Semantic Search](https://arxiv.org/html/2610.05099) | Not checked | 1B to 1.7B models. Finds semantic search beats keyword search |

## CodeScout file F1

| Benchmark | 1.7B | 4B | 14B |
|---|---|---|---|
| SWE-Bench Verified | 55.46 | 68.52 | 68.57 |
| SWE-Bench Pro | 40.96 | 51.77 | 53.63 |
| SWE-Bench Lite | 56.57 | 67.03 | 71.84 |

The 4B nearly matches the 14B on Verified, so it may be the better default if it is fast enough.

## What this means

The model is not our edge at first. Local speed, easy setup and an honest end-to-end token benchmark are. CodeGrep's modest gains are the main warning sign.
