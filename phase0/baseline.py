"""Plain keyword search: BM25 over identifiers, no model. Answers with the top file and its top function."""
from __future__ import annotations

import math
import os
import re
from collections import Counter

from .truth import TEST_PATH, spans

WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]{2,}")


def words(text: str) -> Counter:
    """Whole identifiers plus their snake_case and CamelCase parts, lowercased."""
    out = Counter()
    for w in WORD.findall(text):
        out[w.lower()] += 1
        parts = [p.lower() for p in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+", w) if len(p) > 2]
        if len(parts) > 1:
            out.update(parts)
    return out


def bm25(query: Counter, docs: dict, k1=1.2, b=0.75) -> list:
    size = {d: sum(c.values()) for d, c in docs.items()}
    avg = sum(size.values()) / max(len(docs), 1) or 1
    df = Counter(w for c in docs.values() for w in c if w in query)
    def s(d):
        c = docs[d]
        return sum(math.log(1 + (len(docs) - df[w] + 0.5) / (df[w] + 0.5)) * c[w] * (k1 + 1)
                   / (c[w] + k1 * (1 - b + b * size[d] / avg)) for w in query if w in c)
    return sorted(docs, key=lambda d: (-s(d), d))


def search(issue: str, repo: str, top: int = 1) -> dict:
    """-> {"locations": answer, "ranked": first 10 files}"""
    docs, src = {}, {}
    for d, dirs, files in os.walk(repo):
        dirs[:] = [x for x in dirs if x != ".git"]
        for f in files:
            full = os.path.join(d, f); rel = os.path.relpath(full, repo)
            if f.endswith(".py") and not os.path.islink(full) and not TEST_PATH.search(rel):
                with open(full, encoding="utf8", errors="replace") as fh:
                    src[rel] = fh.read()
                docs[rel] = words(src[rel] + " " + rel)
    query = words(issue)
    ranked, locations = bm25(query, docs), []
    for rel in ranked[:top]:
        loc = {"file": rel, "class_name": None, "function_name": None}
        try:
            lines = src[rel].splitlines()
            funcs = {e: words("\n".join(lines[a - 1:b])) for a, b, _, e in spans(src[rel])}
        except (SyntaxError, ValueError):
            funcs = {}
        if funcs:
            c, _, f = bm25(query, funcs)[0].rpartition(".")
            loc.update(class_name=c or None, function_name=f)
        locations.append(loc)
    return {"locations": locations, "ranked": ranked[:10]}
