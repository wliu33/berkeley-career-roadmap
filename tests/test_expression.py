import pytest

from berkeley_roadmap.prerequisites.expression import And, CourseRef, Or, PrerequisiteParseError, choose, parse


def test_empty_is_none():
    assert parse(None) is None
    assert parse("  ") is None


def test_single_course_normalized():
    assert parse("compsci   61a") == CourseRef("COMPSCI 61A")


def test_and_binds_tighter_than_or():
    node = parse("A 1 and B 2 or C 3")
    assert isinstance(node, Or)
    assert isinstance(node.items[0], And)
    assert node.courses() == {"A 1", "B 2", "C 3"}


def test_parentheses_and_concurrent_marker():
    node = parse("DATA C8 and (COMPSCI 61A or DATA C88C) and (MATH 54* or EECS 16A*)")
    assert isinstance(node, And)
    refs = {r.code: r.concurrent for r in node.refs()}
    assert refs["MATH 54"] is True and refs["DATA C8"] is False
    assert len(node.or_groups()) == 2


def test_is_satisfied_handles_and_or_and_concurrency():
    node = parse("A 1 and (B 2 or C 3*)")
    assert not node.is_satisfied({"A 1"})
    assert node.is_satisfied({"A 1", "B 2"})
    assert not node.is_satisfied({"A 1"}, in_progress={"B 2"})  # B 2 is not concurrent-ok
    assert node.is_satisfied({"A 1"}, in_progress={"C 3"})


def test_nested_alternative_with_and_option():
    node = parse("MATH 53 and (MATH 54 or (EECS 16A and EECS 16B))")
    assert node.is_satisfied({"MATH 53", "EECS 16A", "EECS 16B"})
    assert not node.is_satisfied({"MATH 53", "EECS 16A"})


@pytest.mark.parametrize("bad", ["A 1 and", "(A 1 or B 2", "A 1 B 2", "and A 1", "A 1 or )"])
def test_malformed_expressions_raise(bad):
    with pytest.raises(PrerequisiteParseError):
        parse(bad)


def test_choose_prefers_planned_courses():
    node = parse("X 1 or Y 2")
    assert [r.code for r in choose(node)] == ["X 1"]  # catalog order on ties
    assert [r.code for r in choose(node, {"Y 2"})] == ["Y 2"]


def test_choose_picks_fewest_new_courses():
    node = parse("(A 1 and B 2) or C 3")
    assert [r.code for r in choose(node)] == ["C 3"]
    assert [r.code for r in choose(node, {"A 1", "B 2"})] == ["A 1", "B 2"]
