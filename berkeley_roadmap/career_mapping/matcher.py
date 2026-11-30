"""Match free-text career input to a known career.

Matching is deliberately conservative: if nothing matches well, we say so rather than
inventing a career-to-major relationship.
"""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass

from ..models import Career, Catalog

_STOP = {"a", "an", "the", "i", "want", "to", "be", "become", "in", "of", "and", "work", "as", "career", "job"}


@dataclass
class CareerMatch:
    career: Career
    score: float
    matched_on: str


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9&+ ]", " ", text.lower()).strip()


def _tokens(text: str) -> set[str]:
    return {t for t in _norm(text).split() if t not in _STOP}


def match_career(query: str, catalog: Catalog, limit: int = 3) -> list[CareerMatch]:
    q = _norm(query)
    if not q:
        return []
    q_tokens = _tokens(q)
    results: list[CareerMatch] = []
    for career in catalog.careers.values():
        best = CareerMatch(career, 0.0, "")
        for name in [career.name, *career.aliases, career.id.replace("-", " ")]:
            n = _norm(name)
            if q == n:
                score = 1.0
            else:
                ratio = difflib.SequenceMatcher(None, q, n).ratio()
                n_tokens = _tokens(n)
                overlap = len(q_tokens & n_tokens) / max(len(q_tokens | n_tokens), 1) if n_tokens else 0
                score = max(ratio * 0.9, overlap * 0.85)
                if q_tokens and q_tokens <= n_tokens:
                    score = max(score, 0.6)  # e.g. "data" is part of "data engineer"
            if score > best.score:
                best = CareerMatch(career, score, name)
        results.append(best)
    results.sort(key=lambda m: m.score, reverse=True)
    return [m for m in results[:limit] if m.score >= 0.5]


def resolve_career(query: str, catalog: Catalog) -> Career | None:
    """Return a career only when the match is confident."""
    matches = match_career(query, catalog, limit=2)
    if not matches:
        return None
    top = matches[0]
    if top.score >= 0.8:
        return top.career
    if top.score >= 0.6 and (len(matches) == 1 or top.score - matches[1].score >= 0.1):
        return top.career
    return None
