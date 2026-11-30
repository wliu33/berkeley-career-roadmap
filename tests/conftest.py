import pytest

from berkeley_roadmap.data_collection.seed_loader import load_seed
from berkeley_roadmap.models import Career, CareerCourse, CareerMajor, Catalog, Course, Major, Requirement


@pytest.fixture(scope="session")
def seed():
    catalog, report = load_seed()
    return catalog, report


@pytest.fixture
def tiny_catalog():
    """Small hand-built catalog so tests don't depend on seed data."""
    def c(code, prereq=None, units=4):
        return Course(code=code, title=code.title(), units=units, department="TEST", prerequisites=prereq, catalog_year="2025-26")

    courses = {x.code: x for x in [
        c("TEST 1"),
        c("TEST 2", "TEST 1"),
        c("TEST 3", "TEST 1"),
        c("TEST 4", "TEST 2 and (TEST 3 or TEST 5)"),
        c("TEST 5"),
        c("LAB 1", "TEST 1*"),
        c("TEST 9", "TEST 4 and LAB 1"),
    ]}
    major = Major("test-ba", "Testing, BA", "College", [
        Requirement("Intro", [["TEST 1"]]),
        Requirement("Choice", [["TEST 3"], ["TEST 5"]]),
        Requirement("Capstone", [["TEST 9"]]),
    ])
    career = Career("tester", "Tester", ["qa"], "direct", "Tests things.",
                    [CareerMajor("test-ba", "primary", "Because.")],
                    [CareerCourse("TEST 4", "core", "Core."), CareerCourse("TEST 9", "elective", "Fun.")])
    return Catalog(courses=courses, majors={major.id: major}, careers={career.id: career}, catalog_year="2025-26")
