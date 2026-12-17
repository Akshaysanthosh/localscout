"""Ground truth from a gold patch: which existing files, classes and functions it edits.

Same idea as the CodeScout / LocAgent labels: a function is an answer if the fix changes a line of
it; `Class.method` for methods, outermost function for nested ones. New functions are not answers.
"""
from __future__ import annotations

import ast
import re

TEST_PATH = re.compile(r"(^|/)(tests?|testing)(/|$)|(^|/)(test_[^/]*|[^/]*_test|conftest)\.py$")


def parse_patch(patch: str) -> dict[str, dict]:
    """-> {old_path: {"new": bool, "deleted": set(line), "inserted": set(line before insertion)}}"""
    files, cur, old = {}, None, 0
    for line in patch.splitlines():
        if line.startswith("diff --git "):
            cur = None
        elif line.startswith("--- "):
            path = line[4:].split("\t")[0]
            cur = {"new": path == "/dev/null", "deleted": set(), "inserted": set()}
            name = path[2:] if path.startswith("a/") else path
        elif line.startswith("+++ ") and cur is not None and not cur["deleted"] and not cur["inserted"]:
            new = line[4:].split("\t")[0]
            files[new[2:] if cur["new"] else name] = cur
        elif m := re.match(r"@@ -(\d+)(?:,(\d+))? \+", line):
            old = int(m[1]) if m[2] != "0" else int(m[1]) + 1
        elif cur is not None and line[:1] == "-":
            cur["deleted"].add(old); old += 1
        elif cur is not None and line[:1] == "+":
            cur["inserted"].add(old - 1)
        elif cur is not None and (line[:1] == " " or line == ""):
            old += 1
    return files


def spans(source: str) -> list[tuple[int, int, str, str]]:
    """-> (first line, last line, module, entity) for every top-level function and method."""
    out = []
    for node in ast.parse(source).body:
        for n in ([node] if not isinstance(node, (ast.If, ast.Try)) else ast.walk(node)):
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                out.append((first(n), n.end_lineno, n.name, n.name))
            elif isinstance(n, ast.ClassDef):
                out += [(first(m), m.end_lineno, n.name, f"{n.name}.{m.name}") for m in n.body
                        if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef))]
    return out


def first(n) -> int:
    return min([n.lineno, *(d.lineno for d in n.decorator_list)])


def edited(source: str, change: dict) -> set[str]:
    """Entities whose lines are changed. An insertion counts only strictly inside a function."""
    got = set()
    for a, b, _, ent in spans(source):
        if any(a <= l <= b for l in change["deleted"]) or any(a <= l < b for l in change["inserted"]):
            got.add(ent)
        # code appended to the end of a function: the inserted line follows its last line
        elif b in change["inserted"] and change.get("tail", {}).get(b):
            got.add(ent)
    return got


def tails(patch: str, path: str) -> dict[int, bool]:
    """For insertions after line n: is the first added non-blank line indented deeper than a method?"""
    out, on, old, pending = {}, False, 0, None
    for line in patch.splitlines():
        if line.startswith("--- "):
            on = line[4:].split("\t")[0] == "a/" + path
        elif not on:
            continue
        elif m := re.match(r"@@ -(\d+)(?:,(\d+))? \+", line):
            old = int(m[1]) if m[2] != "0" else int(m[1]) + 1
        elif line[:1] == "+" and not line.startswith("+++"):
            if (old - 1) not in out and line[1:].strip():
                out[old - 1] = line[1:]
        elif line[:1] == "-" or line[:1] == " " or line == "":
            old += 1
    return out


def truth(patch: str, read) -> dict[str, list[str]]:
    """read(path) -> source at the base commit. Only existing, non-test Python files count."""
    files, entities = [], []
    for path, change in parse_patch(patch).items():
        if change["new"] or not path.endswith(".py") or TEST_PATH.search(path):
            continue
        files.append(path)
        src = read(path)
        lines, sp = src.splitlines(), {b: (a, ent) for a, b, _, ent in spans(src)}
        change["tail"] = {}
        for n, text in tails(patch, path).items():
            if n in sp:
                head = next(l for l in lines[sp[n][0] - 1:] if not l.lstrip().startswith("@"))
                change["tail"][n] = len(text) - len(text.lstrip()) > len(head) - len(head.lstrip())
        entities += [f"{path}:{e}" for e in edited(src, change)]
    return {"files": sorted(files), "entities": sorted(set(entities))}
