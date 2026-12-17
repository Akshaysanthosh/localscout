"""CodeScout's OpenHands-Bash scaffold: prompts, tool schemas, tool-call parsing.

Sources (checked 2026-12-17):
- prompts: github.com/adityasoni9998/benchmarks (branch agentic_code_search), the fork the authors
  evaluated with. They match github.com/OpenHands/codescout@f25decf except for "6 turns"
- tool schemas: github.com/OpenHands/software-agent-sdk@85ecfd9
- decoding and turn limits: CodeScout paper (arXiv 2603.17829), section 4.3
tests/test_parity.py checks rendered prompts token-for-token against published rollouts.
"""
from __future__ import annotations

import ast
import json
import re
from pathlib import Path

HERE = Path(__file__).parent
MAX_ITERATIONS = 15  # hard cap in the paper; the prompt itself asks for fewer turns
MAX_CONTEXT = 40960  # 4B training limit; the published runs allowed more
SAMPLING = {"temp": 0.7, "top_p": 0.8, "top_k": 20}
PROMPT_TURNS = 6  # the published runs of both models used the 6-turn prompt (the paper says 4 for 1.7B)
MODELS = {"1.7b": "models/CodeScout-1.7B", "4b": "models/CodeScout-4B"}


def tools() -> list[dict]:
    return json.loads((HERE / "prompts" / "tools.json").read_text())


def system_prompt(turns: int = PROMPT_TURNS) -> str:
    return (HERE / "prompts" / f"system_{turns}turns.j2").read_text()


def user_prompt(issue: str, working_dir: str) -> str:
    from jinja2 import Environment
    t = Environment().from_string((HERE / "prompts" / "user.j2").read_text())
    return t.render(instance={"problem_statement": issue}, working_dir=working_dir)


_CALL = re.compile(r"<tool_call>(.*?)</tool_call>|<tool_call>(.*)", re.DOTALL)


def parse_calls(text: str) -> tuple[str, list[dict]]:
    """vLLM's hermes parser: any malformed call turns the whole reply into plain text."""
    if "<tool_call>" not in text:
        return text, []
    try:
        calls = [json.loads(a or b) for a, b in _CALL.findall(text)]
        calls = [{"name": c["name"], "arguments": c["arguments"]} for c in calls]
    except (json.JSONDecodeError, KeyError, TypeError):
        return text, []
    return text[:text.find("<tool_call>")], calls


def check_locations(args) -> list[dict]:
    """Validate localization_finish arguments. Raises ValueError with a message for the model."""
    locs = args.get("locations") if isinstance(args, dict) else None
    if isinstance(locs, str):
        try:
            locs = json.loads(locs)
        except json.JSONDecodeError:
            try:
                locs = ast.literal_eval(locs)
            except (ValueError, SyntaxError):
                locs = None
    if not isinstance(locs, list):
        raise ValueError("locations: Input should be a valid list")
    out = []
    for loc in locs:
        if not isinstance(loc, dict) or not isinstance(loc.get("file"), str):
            raise ValueError("locations.file: Field required")
        if set(loc) - {"file", "class_name", "function_name"}:
            raise ValueError("locations: Extra inputs are not permitted")
        if any(not isinstance(loc.get(k), (str, type(None))) for k in ("class_name", "function_name")):
            raise ValueError("locations: Input should be a valid string")
        out.append({k: loc.get(k) for k in ("file", "class_name", "function_name")})
    return out
