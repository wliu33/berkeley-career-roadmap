import pytest

from berkeley_roadmap.career_mapping.matcher import match_career, resolve_career


@pytest.mark.parametrize("query,expected", [
    ("Data Engineer", "data-engineer"),
    ("data engineering", "data-engineer"),
    ("SWE", "software-engineer"),
    ("software developer", "software-engineer"),
    ("ML engineer", "machine-learning-engineer"),
    ("doctor", "physician"),
    ("pre-med", "physician"),
    ("registered nurse", "nurse"),
    ("PharmD", "pharmacist"),
    ("product manager", "product-manager"),
    ("investment banking analyst", "financial-analyst"),
    ("data scientist", "data-scientist"),
])
def test_resolves_known_careers(seed, query, expected):
    catalog, _ = seed
    career = resolve_career(query, catalog)
    assert career is not None and career.id == expected


@pytest.mark.parametrize("query", ["astronaut", "underwater basket weaver", "", "data"])
def test_does_not_guess_on_unknown_or_ambiguous(seed, query):
    catalog, _ = seed
    assert resolve_career(query, catalog) is None


def test_ambiguous_query_offers_suggestions(seed):
    catalog, _ = seed
    names = {m.career.id for m in match_career("data", catalog)}
    assert {"data-engineer", "data-scientist"} <= names
