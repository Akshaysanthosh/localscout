import json
from pathlib import Path

import pytest

from phase0 import baseline, score, truth

ROOT = Path(__file__).parent.parent


def test_prediction_matches_published_parser():
    pub = ROOT / "runs/source/published_rollouts.json"
    if not pub.exists():
        pytest.skip("published transcripts not downloaded: python -m phase0.restore")
    for row in json.loads(pub.read_text()).values():
        last = [c for m in row["messages"] for c in m.get("tool_calls", []) if c["name"] == "localization_finish"][-1]
        p = score.prediction(last["arguments"]["locations"])
        assert p["files"] == set(row["prediction"]["files"]) and p["entities"] == set(row["prediction"]["entities"])


def test_f1():
    t = {"files": ["a.py", "b.py"], "entities": ["a.py:A.f"]}
    s = score.score([{"file": "a.py", "class_name": "A", "function_name": "f"}, {"file": "c.py"}], t)
    assert s["file_f1"] == 0.5 and s["func_f1"] == 1.0
    assert score.score(None, t)["file_f1"] == 0 and score.score([], t)["func_f1"] == 0


SRC = "import os\n\nclass A:\n    x = 1\n\n    @dec\n    def f(self):\n        return 1\n\ndef g():\n    def inner():\n        pass\n    return 2\n"


def patch(hunk, path="m.py"):
    return f"diff --git a/{path} b/{path}\n--- a/{path}\n+++ b/{path}\n{hunk}"


def ents(hunk, **k):
    return truth.truth(patch(hunk, **k), lambda p: SRC)


def test_truth():
    assert ents("@@ -7,2 +7,2 @@\n     def f(self):\n-        return 1\n+        return 3\n")["entities"] == ["m.py:A.f"]
    assert ents("@@ -11,1 +11,2 @@\n     def inner():\n+        y = 1\n")["entities"] == ["m.py:g"]
    assert ents("@@ -1,1 +1,2 @@\n import os\n+import sys\n") == {"files": ["m.py"], "entities": []}
    # appended to the body of f, versus a new method after f
    assert ents("@@ -8,1 +8,2 @@\n         return 1\n+        z = 1\n")["entities"] == ["m.py:A.f"]
    assert ents("@@ -8,1 +8,3 @@\n         return 1\n+\n+    def new(self):\n")["entities"] == []
    assert ents("@@ -1 +1 @@\n-import os\n+import re\n", path="tests/test_m.py")["files"] == []


def test_keyword_baseline(tmp_path):
    (tmp_path / "a.py").write_text("def parse_header(x):\n    return x\n\ndef other():\n    pass\n")
    (tmp_path / "b.py").write_text("def unrelated():\n    pass\n")
    (tmp_path / "test_a.py").write_text("parse_header " * 50)
    r = baseline.search("`parse_header` fails on empty input", str(tmp_path))
    assert r["locations"] == [{"file": "a.py", "class_name": None, "function_name": "parse_header"}]
