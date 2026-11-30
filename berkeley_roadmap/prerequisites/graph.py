"""Prerequisite dependency graph built on NetworkX.

Edges point from a prerequisite to the course that requires it. Edge attributes:

- ``concurrent``: the prerequisite may be taken in the same term.
- ``alternative``: the edge sits inside an OR group (one of several options).
"""

from __future__ import annotations

from dataclasses import dataclass

import networkx as nx

from ..models import Course
from .expression import Node, Or, choose, parse


@dataclass
class GraphReport:
    cycles: list[list[str]]
    roots: list[str]
    external: list[str]
    longest_chain: list[str]


def build_graph(courses: dict[str, Course]) -> nx.DiGraph:
    """Full prerequisite graph over every course (alternatives included)."""
    g = nx.DiGraph()
    for code, course in courses.items():
        g.add_node(code, external=False, title=course.title)
    for code, course in courses.items():
        node = parse(course.prerequisites)
        if node is None:
            continue
        alt_codes = {c for grp in node.or_groups() for c in grp.courses()}
        for ref in node.refs():
            if ref.code not in g:
                g.add_node(ref.code, external=True, title="(not in database)")
            g.add_edge(ref.code, code, concurrent=ref.concurrent, alternative=ref.code in alt_codes)
    return g


def find_cycles(g: nx.DiGraph) -> list[list[str]]:
    """Cycles over strict (non-concurrent) prerequisite edges. A valid catalog has none."""
    strict = nx.DiGraph((u, v) for u, v, d in g.edges(data=True) if not d.get("concurrent"))
    return [sorted(c) for c in nx.simple_cycles(strict)]


def topological_order(g: nx.DiGraph) -> list[str]:
    """Deterministic topological order (ties broken by course code)."""
    return list(nx.lexicographical_topological_sort(g))


def prerequisite_chain(courses: dict[str, Course], code: str, preferred: set[str] | None = None) -> list[str]:
    """Longest chain of required prerequisites leading to ``code`` (using one choice per OR)."""
    preferred = preferred or set()
    memo: dict[str, list[str]] = {}

    def longest(c: str, stack: frozenset[str]) -> list[str]:
        if c in memo:
            return memo[c]
        if c in stack or c not in courses:
            return [c]
        picks = choose(parse(courses[c].prerequisites), preferred)
        best: list[str] = []
        for ref in picks:
            chain = longest(ref.code, stack | {c})
            if len(chain) > len(best):
                best = chain
        memo[c] = best + [c]
        return memo[c]

    return longest(code, frozenset())


def analyze(courses: dict[str, Course]) -> GraphReport:
    g = build_graph(courses)
    roots = sorted(n for n in g if g.in_degree(n) == 0 and not g.nodes[n]["external"])
    external = sorted(n for n in g if g.nodes[n]["external"])
    longest: list[str] = []
    for code in courses:
        chain = prerequisite_chain(courses, code)
        if len(chain) > len(longest):
            longest = chain
    return GraphReport(cycles=find_cycles(g), roots=roots, external=external, longest_chain=longest)


def or_alternatives(course: Course) -> list[Or]:
    node = parse(course.prerequisites)
    return node.or_groups() if node else []
