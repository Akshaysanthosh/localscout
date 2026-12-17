# localscout

Local code-search subagent for coding agents. Read `docs/design.md` and `docs/roadmap.md` before changing anything.

- Phase 0 comes first. Don't build the product until its test passes.
- Never pass model output to a shell. Use the command allowlist.
- Report benchmark results with the script, model, machine and sample size. Include failures.
- Timing on this laptop varies between runs, so interleave the variants being compared.
- kvbranch lives in the sibling folder `../kvbranch/kvbranch`. Don't edit it from here.
- Keep model files in `models/`, which git ignores.
