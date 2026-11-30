from berkeley_roadmap.roadmap.export import roadmap_to_dict
from berkeley_roadmap.roadmap.generator import generate_roadmap


def test_prerequisite_closure_and_or_resolution(tiny_catalog):
    rm = generate_roadmap(tiny_catalog.careers["tester"], tiny_catalog)
    # TEST 4 needs TEST 2 and (TEST 3 or TEST 5); TEST 3 listed first -> chosen.
    assert set(rm.courses) == {"TEST 1", "TEST 2", "TEST 3", "TEST 4", "TEST 9", "LAB 1"}
    assert rm.courses["TEST 3"].role == "prerequisite"
    assert rm.courses["TEST 4"].role == "core"


def test_prefer_switches_alternative(tiny_catalog):
    rm = generate_roadmap(tiny_catalog.careers["tester"], tiny_catalog, prefer={"TEST 5"})
    assert "TEST 5" in rm.courses and "TEST 3" not in rm.courses


def test_completed_courses_are_skipped(tiny_catalog):
    rm = generate_roadmap(tiny_catalog.careers["tester"], tiny_catalog, completed={"TEST 1"})
    assert "TEST 1" not in rm.courses
    assert rm.courses["TEST 2"].level == 0


def test_completed_career_course_is_not_rescheduled(tiny_catalog):
    rm = generate_roadmap(tiny_catalog.careers["tester"], tiny_catalog, completed={"TEST 4"})
    assert "TEST 4" not in rm.courses
    assert "TEST 2" not in rm.courses  # only needed for TEST 4


def test_levels_and_stages(tiny_catalog):
    rm = generate_roadmap(tiny_catalog.careers["tester"], tiny_catalog)
    lv = {c: rc.level for c, rc in rm.courses.items()}
    assert lv["TEST 1"] == 0 and lv["TEST 2"] == 1 and lv["TEST 4"] == 2 and lv["TEST 9"] == 3
    assert lv["LAB 1"] == 0  # concurrent prerequisite may share a level
    assert rm.courses["TEST 1"].stage == "Foundations"


def test_term_schedule_respects_prerequisites(tiny_catalog):
    rm = generate_roadmap(tiny_catalog.careers["tester"], tiny_catalog, per_term=2)
    term = {c: rc.term for c, rc in rm.courses.items()}
    for u, v, d in rm.graph.edges(data=True):
        assert term[u] <= term[v] if d["concurrent"] else term[u] < term[v]
    assert all(len(t) <= 2 for t in rm.terms)
    assert sum(len(t) for t in rm.terms) == len(rm.courses)


def test_no_electives(tiny_catalog):
    rm = generate_roadmap(tiny_catalog.careers["tester"], tiny_catalog, include_electives=False)
    assert "TEST 9" not in rm.courses and "LAB 1" not in rm.courses


def test_major_coverage(tiny_catalog):
    rm = generate_roadmap(tiny_catalog.careers["tester"], tiny_catalog)
    cov = rm.majors[0]
    assert cov.covered == ["Intro", "Choice", "Capstone"] and cov.missing == []
    link = rm.courses["TEST 3"].major_links[0]
    assert link.requirement == "Choice" and link.required is False


def test_unverified_warning_and_export(tiny_catalog):
    rm = generate_roadmap(tiny_catalog.careers["tester"], tiny_catalog)
    assert any("not been verified" in w for w in rm.warnings)
    data = roadmap_to_dict(rm)
    assert data["career"]["name"] == "Tester"
    assert {e["from"] for e in data["edges"]} <= {c["code"] for c in data["courses"]}


def test_every_seed_career_generates_valid_roadmap(seed):
    catalog, _ = seed
    for career in catalog.careers.values():
        rm = generate_roadmap(career, catalog)
        assert rm.courses, career.id
        for cc in career.courses:
            assert cc.code in rm.courses
        for code, rc in rm.courses.items():
            # Every chosen prerequisite is in the plan and ordered before the course.
            for p in rc.chosen_prereqs:
                assert rm.courses[p].term < rc.term, (career.id, p, code)
