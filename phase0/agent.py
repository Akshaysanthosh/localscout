"""Run a CodeScout model through the scaffold with MLX."""
from __future__ import annotations

import json
import time
import zlib

import mlx.core as mx
from mlx_lm import load
from mlx_lm.generate import generate_step
from mlx_lm.models.cache import make_prompt_cache, trim_prompt_cache

from . import scaffold as sc
from .terminal import Terminal

MAX_NEW_TOKENS = 8192


def make_sampler(temp: float, top_p: float, top_k: int):
    """Temperature, then top-k, then top-p: the order vLLM uses."""
    def sample(logprobs):
        idx = mx.argsort(-logprobs, axis=-1)[..., :top_k]
        lp = mx.take_along_axis(logprobs, idx, axis=-1) / temp
        p = mx.softmax(lp, axis=-1)
        before = mx.cumsum(p, axis=-1) - p
        lp = mx.where(before < top_p, lp, -mx.inf)
        return mx.take_along_axis(idx, mx.random.categorical(lp)[..., None], axis=-1)[..., 0]
    return sample


class Model:
    def __init__(self, name: str):
        self.name = name
        path = sc.HERE.parent / sc.MODELS[name]
        if not path.exists():
            raise SystemExit(f"{path} not found. Run: scripts/fetch_model.sh OpenHands/{path.name}")
        self.model, self.tok = load(str(path))
        self.sampler = make_sampler(**{"temp": sc.SAMPLING["temp"], "top_p": sc.SAMPLING["top_p"],
                                       "top_k": sc.SAMPLING["top_k"]})
        self.eos = set(self.tok.eos_token_ids)

    def render(self, messages) -> list[int]:
        return self.tok.apply_chat_template(messages, tools=sc.tools(), add_generation_prompt=True,
                                            tokenize=True, return_dict=False)

    def start(self, seed: int):
        mx.random.seed(seed)
        self.cache, self.cached = make_prompt_cache(self.model), []

    def reply(self, messages) -> dict:
        ids = self.render(messages)
        if len(ids) >= sc.MAX_CONTEXT:
            return {"overflow": True, "prompt_tokens": len(ids)}
        same = 0
        while same < min(len(ids) - 1, len(self.cached)) and ids[same] == self.cached[same]:
            same += 1
        trim_prompt_cache(self.cache, len(self.cached) - same)
        t0, first, out = time.perf_counter(), None, []
        limit = min(MAX_NEW_TOKENS, sc.MAX_CONTEXT - len(ids))
        stop = "length"
        for tok, _ in generate_step(mx.array(ids[same:]), self.model, max_tokens=limit,
                                    sampler=self.sampler, prompt_cache=self.cache):
            first = first or time.perf_counter()
            if tok in self.eos:
                stop = "eos"; break
            out.append(tok)
        t1 = time.perf_counter()
        # generate_step may have already fed one token past the last one we kept
        held = self.cache[0].offset
        self.cached = (ids + out)[:held]
        if held > len(self.cached):
            trim_prompt_cache(self.cache, held - len(self.cached))
        return {"text": self.tok.decode(out), "stop": stop, "prompt_tokens": len(ids), "reused_tokens": same,
                "new_tokens": len(out), "prefill_s": (first or t1) - t0, "decode_s": t1 - (first or t1)}


def search(model: Model, issue: str, repo_dir: str, shown_root: str, seed: int = 0) -> dict:
    """One localisation run. -> locations (None if it never answered) plus a full transcript."""
    t0 = time.perf_counter()
    term = Terminal(repo_dir, shown_root)
    model.start(seed)
    messages = [{"role": "system", "content": sc.system_prompt()},
                {"role": "user", "content": sc.user_prompt(issue, shown_root)}]
    turns, locations, end, tool_s = [], None, "max_iterations", 0.0
    for _ in range(sc.MAX_ITERATIONS):
        r = model.reply(messages)
        turns.append({k: v for k, v in r.items() if k != "text"})
        if r.get("overflow"):
            end = "context_overflow"; break
        content, calls = sc.parse_calls(r["text"])
        msg = {"role": "assistant", "content": content}
        if calls:
            msg["tool_calls"] = [{"type": "function", "function": c} for c in calls]
        messages.append(msg)
        if not calls:
            end = "no_tool_call"; break
        t1 = time.perf_counter()
        for c in calls:
            args = c["arguments"]
            if c["name"] == "terminal":
                cmd = args.get("command") if isinstance(args, dict) else None
                obs = (term.observe(cmd) if isinstance(cmd, str) else
                       f"Error validating args {json.dumps(args)} for tool 'terminal': command: Field required")
            elif c["name"] == "localization_finish":
                try:
                    locations = sc.check_locations(args)
                    obs, end = json.dumps(locations, indent=2), "finished"
                except ValueError as e:
                    obs = f"Error validating args {json.dumps(args)} for tool 'localization_finish': {e}"
            else:
                obs = f"Tool '{c['name']}' not found. Available: ['terminal', 'localization_finish']"
            messages.append({"role": "tool", "content": obs})
        tool_s += time.perf_counter() - t1
        if end == "finished":
            break
    return {"locations": locations, "end": end, "turns": turns, "wall_s": time.perf_counter() - t0,
            "tool_s": tool_s, "refusals": term.refusals, "messages": messages[2:], "seed": seed}


def seed_for(instance_id: str, base: int = 0) -> int:
    return base * 1_000_003 + zlib.crc32(instance_id.encode()) % 1_000_003
