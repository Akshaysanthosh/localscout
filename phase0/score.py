"""Scoring, identical to the authors' eval: exact string match, F1 averaged over issues, no answer = 0."""
from __future__ import annotations

import random


def prediction(locations) -> dict[str, set]:
    files, entities = set(), set()
    for l in locations or []:
        f, c, fn = l["file"], l.get("class_name"), l.get("function_name")
        if not f.strip():
            continue
        files.add(f)
        if fn:
            entities.add(f"{f}:{c}.{fn}" if c else f"{f}:{fn}")
    return {"files": files, "entities": entities}


def prf(pred: set, true: set) -> tuple[float, float, float]:
    hit = len(pred & true)
    p, r = (hit / len(pred) if pred else 0.0), (hit / len(true) if true else 0.0)
    return p, r, (2 * p * r / (p + r) if hit else 0.0)


def score(locations, truth) -> dict[str, float]:
    pred = prediction(locations)
    out = {}
    for level, key in (("file", "files"), ("func", "entities")):
        out[f"{level}_p"], out[f"{level}_r"], out[f"{level}_f1"] = prf(pred[key], set(truth[key]))
    return out


def mean_ci(xs, seed=0, n=10_000) -> tuple[float, float, float]:
    """Mean with a 95% bootstrap interval over issues."""
    rng, k = random.Random(seed), len(xs)
    if not k:
        return (float("nan"),) * 3
    ms = sorted(sum(rng.choices(xs, k=k)) / k for _ in range(n))
    return sum(xs) / k, ms[int(0.025 * n)], ms[int(0.975 * n)]
