"""Our rendered prompts must cost exactly as many tokens as the authors' published runs."""
import json
import re
from pathlib import Path

import pytest

from phase0 import scaffold as sc

ROOT = Path(__file__).parent.parent
PUB = ROOT / "runs/source/published_rollouts.json"


@pytest.mark.parametrize("name", sc.MODELS)
def test_prompt_tokens_match(name):
    path = ROOT / sc.MODELS[name]
    if not (path / "tokenizer.json").exists():
        pytest.skip("model not downloaded")
    if not PUB.exists():
        pytest.skip("published transcripts not downloaded: python -m phase0.restore")
    from transformers import AutoTokenizer
    tok, row = AutoTokenizer.from_pretrained(path), json.loads(PUB.read_text())[name]
    shown, n = row["messages"], 0
    user = shown[1]["content"]
    wd = re.search(r"directory (/tmp/\S+) \.", user)[1]
    issue = user.split("<issue_description>\n", 1)[1].rsplit("\n</issue_description>", 1)[0]
    assert sc.system_prompt() == shown[0]["content"]
    assert sc.user_prompt(issue, wd) == user
    ms = []
    for m in shown:
        if m["role"] == "assistant":
            ids = tok.apply_chat_template(ms, tools=sc.tools(), add_generation_prompt=True, tokenize=True, return_dict=False)
            assert len(ids) == row["prompt_tokens"][n]; n += 1
            m = {**m, "tool_calls": [{"type": "function", "function": c} for c in m["tool_calls"]]}
        ms.append(m)
    assert n == len(row["prompt_tokens"])


def test_parse_calls():
    two = '<tool_call>\n{"name": "terminal", "arguments": {"command": "ls"}}\n</tool_call>' * 2
    assert [c["name"] for c in sc.parse_calls(two)[1]] == ["terminal"] * 2
    assert sc.parse_calls("<tool_call>\n{bad json}\n</tool_call>")[1] == []
    assert sc.parse_calls("just words") == ("just words", [])


def test_check_locations():
    assert sc.check_locations({"locations": [{"file": "a.py"}]}) == [{"file": "a.py", "class_name": None, "function_name": None}]
    assert sc.check_locations({"locations": '[{"file": "a.py"}]'})[0]["file"] == "a.py"
    for bad in ({}, {"locations": "x"}, {"locations": [{"class_name": "A"}]}, {"locations": [{"file": "a", "zz": 1}]}):
        with pytest.raises(ValueError):
            sc.check_locations(bad)


def test_sampler_matches_temperature_topk_topp():
    import mlx.core as mx
    import numpy as np
    from phase0.agent import make_sampler
    logp = np.log(np.array([0.4, 0.3, 0.2, 0.07, 0.03]))
    mx.random.seed(0)
    s = make_sampler(temp=0.7, top_p=0.8, top_k=4)
    got = np.bincount(np.array(s(mx.broadcast_to(mx.array(logp), (20000, 5)))), minlength=5) / 20000
    p = np.exp(logp / 0.7) * [1, 1, 1, 1, 0]
    p /= p.sum()
    keep = p * ((np.cumsum(p) - p) < 0.8)
    assert np.allclose(got, keep / keep.sum(), atol=0.015)
