from berkeley_roadmap.data_collection.catalog_client import decode_devalue, parse_course_payload
from berkeley_roadmap.database import repository
from berkeley_roadmap.prerequisites.graph import analyze
from berkeley_roadmap.reviews.links import reddit_search_url, search_terms
from berkeley_roadmap.reviews.reddit import count_themes


def test_seed_data_is_valid(seed):
    catalog, report = seed
    assert report.ok, report.errors
    assert len(catalog.courses) > 50
    assert analyze(catalog.courses).cycles == []


def test_every_course_has_required_fields(seed):
    catalog, _ = seed
    for c in catalog.courses.values():
        assert c.title and c.units and c.description and c.department, c.code
        assert c.verification in {"verified", "unverified"}


def test_database_round_trip(seed, tmp_path):
    catalog, _ = seed
    db = tmp_path / "t.sqlite"
    counts = repository.write_catalog(catalog, db)
    assert counts["courses"] == len(catalog.courses)
    back = repository.read_catalog(db)
    assert back.courses.keys() == catalog.courses.keys()
    assert back.courses["DATA C100"].prerequisites == catalog.courses["DATA C100"].prerequisites
    assert back.majors["data-science-ba"].requirements[0].options == catalog.majors["data-science-ba"].requirements[0].options
    assert [c.code for c in back.careers["data-engineer"].courses] == [c.code for c in catalog.careers["data-engineer"].courses]


def test_review_cache(tmp_path):
    db = tmp_path / "r.sqlite"
    repository.put_cached_reviews("COMPSCI 61A", "reddit", {"posts": []}, db)
    fetched_at, payload = repository.get_cached_reviews("COMPSCI 61A", "reddit", db)
    assert payload == {"posts": []} and fetched_at


def test_devalue_decoding_and_course_extraction():
    # Minimal payload in the same shape the official catalog serves.
    payload = [
        {"data": 1},
        ["ShallowReactive", 2],
        {"course-1": 3},
        {"course": 4},
        {"code": 5, "subjectCode": 6, "courseNumber": 7, "longName": 8, "description": 9, "credits": 10, "requisites": 13},
        "COMPSCI61B", "COMPSCI", "61B", "Data Structures", "  Trees  and graphs. ",
        {"creditHours": 11}, {"value": 12, "operator": 14}, 4,
        {"requisitesSimple": 15}, "",
        [16], {"type": 17, "rules": 18, "showInCatalog": 19}, "Prerequisite", [20], True,
        {"condition": 21, "value": 22}, "freeformText", "COMPSCI 61A or equivalent.",
    ]
    assert decode_devalue(payload)["data"]["course-1"]["course"]["code"] == "COMPSCI61B"
    oc = parse_course_payload(payload, "123")
    assert oc.display_code == "COMPSCI 61B"
    assert oc.units_text == "4" and oc.description == "Trees and graphs."
    assert oc.requisites == [{"type": "Prerequisite", "text": "COMPSCI 61A or equivalent."}]
    assert oc.url.endswith("/courses/123")


def test_review_links_use_student_names():
    assert search_terms("COMPSCI 61A")[0] == "CS 61A"
    assert search_terms("DATA C100")[0] == "Data 100"
    assert reddit_search_url("COMPSCI 61A").startswith("https://www.reddit.com/r/berkeley/search/")


def test_theme_counting():
    themes = count_themes(["The midterm was brutal", "projects took 20 hours a week", "great lecture"])
    assert themes["exams"] == 1 and themes["workload"] == 1 and themes["teaching"] == 1
