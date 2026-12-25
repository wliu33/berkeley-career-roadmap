from berkeley_roadmap.cli import resolve_course_code
from berkeley_roadmap.visualization.site import build_site


def test_site_has_a_page_for_every_career(seed, tmp_path):
    catalog, _ = seed
    pages = build_site(catalog, tmp_path)
    index = (tmp_path / "index.html").read_text()
    assert len(pages) == len(catalog.careers) + 1
    for career in catalog.careers.values():
        page = tmp_path / "careers" / f"{career.id}.html"
        assert f"careers/{career.id}.html" in index
        assert "../index.html" in page.read_text()
        assert "/*__DATA__*/" not in page.read_text()


def test_old_math_numbers_still_work(seed):
    catalog, _ = seed
    assert resolve_course_code("math 1a", catalog) == "MATH 51"
    assert resolve_course_code("Math 1B", catalog) == "MATH 52"
