"""Generate a career-specific roadmap: course selection, prerequisite closure, staging,
and a suggested term-by-term sequence."""

from __future__ import annotations

from dataclasses import dataclass, field

import networkx as nx

from ..models import Career, Catalog, Course, Major
from ..prerequisites.expression import choose, parse

ROLE_ORDER = {"core": 0, "recommended": 1, "prerequisite": 2, "elective": 3}
STAGES = ["Foundations", "Building Blocks", "Intermediate", "Advanced & Specialized"]


@dataclass
class MajorLink:
    major_id: str
    major_name: str
    requirement: str
    required: bool  # True when this is the only option for the requirement


@dataclass
class RoadmapCourse:
    course: Course
    role: str  # core | recommended | elective | prerequisite
    why: str
    level: int = 0
    stage: str = ""
    term: int | None = None
    chosen_prereqs: list[str] = field(default_factory=list)
    concurrent_prereqs: list[str] = field(default_factory=list)
    unlocks: list[str] = field(default_factory=list)
    major_links: list[MajorLink] = field(default_factory=list)
    external_prereqs: list[str] = field(default_factory=list)


@dataclass
class Alternative:
    courses: list[str]  # courses whose prerequisites contain this OR group
    options: list[str]  # textual options of the OR group
    chosen: str


@dataclass
class MajorCoverage:
    major: Major
    fit: str
    why: str
    covered: list[str]
    missing: list[str]


@dataclass
class Roadmap:
    career: Career
    catalog_year: str
    courses: dict[str, RoadmapCourse]
    order: list[str]
    terms: list[list[str]]
    alternatives: list[Alternative]
    majors: list[MajorCoverage]
    warnings: list[str]
    graph: nx.DiGraph

    def by_stage(self) -> dict[str, list[RoadmapCourse]]:
        out: dict[str, list[RoadmapCourse]] = {s: [] for s in STAGES}
        for code in self.order:
            rc = self.courses[code]
            out[rc.stage].append(rc)
        return {k: v for k, v in out.items() if v}


def _stage_for(level: int) -> str:
    return STAGES[min(level, len(STAGES) - 1)]


def generate_roadmap(
    career: Career,
    catalog: Catalog,
    prefer: set[str] | None = None,
    include_electives: bool = True,
    per_term: int = 3,
    completed: set[str] | None = None,
) -> Roadmap:
    prefer = set(prefer or ())
    completed = set(completed or ())
    courses = catalog.courses
    warnings: list[str] = []

    wanted = [cc for cc in career.courses if include_electives or cc.role != "elective"]
    selected: dict[str, RoadmapCourse] = {}
    for cc in wanted:
        if cc.code in completed:
            continue
        if cc.code not in courses:
            warnings.append(f"{cc.code} is listed for this career but missing from the course database.")
            continue
        selected[cc.code] = RoadmapCourse(courses[cc.code], cc.role, cc.why)

    # Prerequisite closure: resolve OR groups toward courses already planned (or preferred).
    alternatives: list[Alternative] = []
    choices: dict[str, list] = {}
    changed = True
    while changed:
        changed = False
        planned = set(selected) | prefer | completed
        for code in list(selected):
            node = parse(courses[code].prerequisites)
            picks = choose(node, planned)
            if [r.code for r in choices.get(code, [])] != [r.code for r in picks]:
                choices[code] = picks
                changed = True
            for ref in picks:
                if ref.code in selected or ref.code in completed:
                    continue
                if ref.code not in courses:
                    continue
                selected[ref.code] = RoadmapCourse(courses[ref.code], "prerequisite",
                                                   f"Prerequisite for {code}.")
                changed = True

    # Drop auto-added prerequisites that are no longer needed after OR re-resolution.
    needed = {c for c in selected if selected[c].role != "prerequisite"}
    stack = list(needed)
    while stack:
        c = stack.pop()
        for ref in choices.get(c, []):
            if ref.code in selected and ref.code not in needed:
                needed.add(ref.code)
                stack.append(ref.code)
    selected = {c: rc for c, rc in selected.items() if c in needed}

    # Build the chosen-path graph.
    g = nx.DiGraph()
    g.add_nodes_from(selected)
    for code, rc in selected.items():
        for ref in choices.get(code, []):
            if ref.code not in courses:
                rc.external_prereqs.append(ref.code)
                continue
            if ref.code in completed:
                continue
            g.add_edge(ref.code, code, concurrent=ref.concurrent)
            (rc.concurrent_prereqs if ref.concurrent else rc.chosen_prereqs).append(ref.code)
        node = parse(courses[code].prerequisites)
        if node:
            for grp in node.or_groups():
                picked = [r.code for r in choices.get(code, []) if r.code in grp.courses()]
                options = [_option_text(i) for i in grp.items]
                chosen = " + ".join(picked) if picked else "(already completed)"
                existing = next((a for a in alternatives if a.options == options and a.chosen == chosen), None)
                if existing:
                    existing.courses.append(code)
                else:
                    alternatives.append(Alternative([code], options, chosen))

    if not nx.is_directed_acyclic_graph(g):
        cycle = nx.find_cycle(g)
        warnings.append(f"Circular prerequisite detected: {cycle}. Ordering may be invalid.")
        order = sorted(g)
    else:
        order = list(nx.lexicographical_topological_sort(
            g, key=lambda c: (ROLE_ORDER.get(selected[c].role, 9), c)))

    # Levels: strict prereqs push a course one level later; concurrent ones may share a level.
    for code in order:
        lvl = 0
        for pred in g.predecessors(code):
            step = 0 if g.edges[pred, code]["concurrent"] else 1
            lvl = max(lvl, selected[pred].level + step)
        selected[code].level = lvl
        selected[code].stage = _stage_for(lvl)
        selected[code].unlocks = sorted(g.successors(code))
    order.sort(key=lambda c: (selected[c].level, ROLE_ORDER.get(selected[c].role, 9), c))

    terms = _schedule(order, selected, g, per_term)

    majors = _major_coverage(career, catalog, selected, completed)
    unverified = sorted(c for c, rc in selected.items() if not rc.course.is_verified)
    if unverified:
        warnings.append(
            f"{len(unverified)} of {len(selected)} courses have not been verified against the official "
            f"{catalog.catalog_year} catalog. Confirm prerequisites with the catalog and an advisor.")
    ext = sorted({e for rc in selected.values() for e in rc.external_prereqs})
    if ext:
        warnings.append(f"Prerequisites outside this database (check manually): {', '.join(ext)}.")
    warnings.append("Term placement assumes every course is offered every term; check the class schedule.")

    return Roadmap(career, catalog.catalog_year, selected, order, terms, alternatives, majors, warnings, g)


def _option_text(node) -> str:
    return " + ".join(sorted(node.courses())) if not hasattr(node, "code") else node.code


def _schedule(order: list[str], selected: dict[str, RoadmapCourse], g: nx.DiGraph, per_term: int) -> list[list[str]]:
    """Greedy list scheduling honoring strict and concurrent prerequisites."""
    # Critical-path length (longest chain of dependents) prioritizes bottleneck courses.
    tail: dict[str, int] = {}
    for c in reversed(list(nx.topological_sort(g)) if nx.is_directed_acyclic_graph(g) else order):
        tail[c] = 1 + max((tail.get(s, 0) for s in g.successors(c)), default=0)

    remaining = list(order)
    terms: list[list[str]] = []
    placed: dict[str, int] = {}
    guard = 0
    while remaining and guard < 40:
        guard += 1
        t = len(terms)
        term: list[str] = []
        ready = [c for c in remaining if all(
            p in placed and (placed[p] < t or (g.edges[p, c]["concurrent"] and placed[p] <= t))
            for p in g.predecessors(c))]
        # Concurrent prerequisites placed in this same term can unlock more courses.
        ready.sort(key=lambda c: (selected[c].role == "elective", -tail.get(c, 0), selected[c].level, c))
        for c in ready:
            if len(term) >= per_term:
                break
            preds_ok = all(p in placed and (placed[p] < t or (g.edges[p, c]["concurrent"] and p in term))
                           for p in g.predecessors(c))
            if preds_ok:
                term.append(c)
                placed[c] = t
        # Second pass for courses whose concurrent prereq was just placed this term.
        for c in remaining:
            if len(term) >= per_term or c in term:
                continue
            if all(p in placed and (placed[p] < t or (g.edges[p, c]["concurrent"] and placed[p] == t))
                   for p in g.predecessors(c)):
                term.append(c)
                placed[c] = t
        if not term:
            break
        remaining = [c for c in remaining if c not in placed]
        terms.append(term)
    for code, t in placed.items():
        selected[code].term = t + 1
    return terms


def _major_coverage(career: Career, catalog: Catalog, selected: dict[str, RoadmapCourse],
                    completed: set[str]) -> list[MajorCoverage]:
    have = set(selected) | completed
    out = []
    for cm in career.majors:
        major = catalog.majors.get(cm.major_id)
        if not major:
            continue
        covered, missing = [], []
        for req in major.requirements:
            if any(set(opt) <= have for opt in req.options):
                covered.append(req.label)
            else:
                missing.append(f"{req.label} ({' or '.join(' + '.join(o) for o in req.options)})")
            for code in req.course_codes() & set(selected):
                selected[code].major_links.append(MajorLink(major.id, major.name, req.label, len(req.options) == 1))
        out.append(MajorCoverage(major, cm.fit, cm.why, covered, missing))
    return out
