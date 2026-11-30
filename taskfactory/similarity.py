"""Dependency-free TF-IDF cosine similarity used for the variation check."""

from __future__ import annotations

import math
import re
from collections import Counter

STOP = set("""a an the and or of to in on for is are be by with as it this that
must should when if not no from at into can its their each value values new
existing behaviour behavior test tests suite keep passing change click""".split())


def tokens(text: str) -> list[str]:
    words = re.findall(r"[a-zA-Z_][a-zA-Z0-9_]+", text.lower())
    return [w for w in words if w not in STOP and len(w) > 2]


def tfidf_vectors(docs: list[str]) -> list[dict[str, float]]:
    toks = [Counter(tokens(d)) for d in docs]
    n = len(docs)
    df = Counter(t for c in toks for t in c)
    vecs = []
    for c in toks:
        total = sum(c.values()) or 1
        vecs.append({t: (v / total) * (math.log((1 + n) / (1 + df[t])) + 1)
                     for t, v in c.items()})
    return vecs


def cosine(a: dict[str, float], b: dict[str, float]) -> float:
    dot = sum(v * b.get(t, 0.0) for t, v in a.items())
    na = math.sqrt(sum(v * v for v in a.values()))
    nb = math.sqrt(sum(v * v for v in b.values()))
    return dot / (na * nb) if na and nb else 0.0


def similarity_matrix(docs: list[str]) -> list[list[float]]:
    vecs = tfidf_vectors(docs)
    return [[round(cosine(a, b), 3) for b in vecs] for a in vecs]


def jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a | b else 0.0
