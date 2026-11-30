from berkeley_roadmap.models import Course
from berkeley_roadmap.prerequisites.graph import analyze, build_graph, find_cycles, prerequisite_chain, topological_order


def _c(code, prereq=None):
    return Course(code=code, title=code, units=4, department="T", prerequisites=prereq)


def test_edges_point_from_prereq_to_course(tiny_catalog):
    g = build_graph(tiny_catalog.courses)
    assert g.has_edge("TEST 1", "TEST 2")
    assert g.edges["TEST 3", "TEST 4"]["alternative"] is True
    assert g.edges["TEST 2", "TEST 4"]["alternative"] is False
    assert g.edges["TEST 1", "LAB 1"]["concurrent"] is True


def test_topological_order_respects_all_edges(tiny_catalog):
    g = build_graph(tiny_catalog.courses)
    order = topological_order(g)
    for u, v in g.edges:
        assert order.index(u) < order.index(v)


def test_cycle_detection():
    courses = {c.code: c for c in [_c("A 1", "C 3"), _c("B 2", "A 1"), _c("C 3", "B 2"), _c("D 4")]}
    cycles = find_cycles(build_graph(courses))
    assert cycles == [["A 1", "B 2", "C 3"]]


def test_concurrent_pairs_are_not_cycles():
    courses = {c.code: c for c in [_c("CHEM 1", "LAB 1*"), _c("LAB 1", "CHEM 1*")]}
    assert find_cycles(build_graph(courses)) == []


def test_external_prereqs_and_roots(tiny_catalog):
    courses = dict(tiny_catalog.courses)
    courses["NEW 1"] = _c("NEW 1", "GHOST 99")
    rep = analyze(courses)
    assert rep.external == ["GHOST 99"]
    assert "TEST 1" in rep.roots and "TEST 5" in rep.roots
    assert "GHOST 99" not in rep.roots


def test_prerequisite_chain(tiny_catalog):
    assert prerequisite_chain(tiny_catalog.courses, "TEST 9") == ["TEST 1", "TEST 2", "TEST 4", "TEST 9"]
