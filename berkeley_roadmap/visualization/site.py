"""Static website: a career picker plus one interactive roadmap page per career."""

from __future__ import annotations

import html
from pathlib import Path

from ..models import Catalog
from ..reviews.aggregator import get_reviews, load_instructors
from ..roadmap.export import roadmap_to_dict
from ..roadmap.generator import generate_roadmap
from .interactive import render_html

INDEX_TEMPLATE = Path(__file__).with_name("index_template.html")


def _card(data: dict, href: str, aliases: list[str]) -> str:
    career = data["career"]
    core = [c["code"] for c in data["courses"] if c["role"] == "core"][:4]
    label = "Pre-professional" if career["pathway"] == "pre-professional" else "Direct from undergrad"
    keywords = " ".join([career["name"], *aliases, *(c["code"] for c in data["courses"]),
                         *(m["name"] for m in data["majors"])]).lower()
    chips = "".join(f"<li>{html.escape(code)}</li>" for code in core)
    return (
        f'<a class="card" href="{html.escape(href)}" data-keywords="{html.escape(keywords)}">'
        f'<span class="path">{label}</span><h2>{html.escape(career["name"])}</h2>'
        f'<p>{html.escape(career["summary"])}</p><ul>{chips}</ul>'
        f'<span class="meta">{len(data["courses"])} courses, {len(data["terms"])} terms</span></a>'
    )


def build_site(catalog: Catalog, out_dir: Path) -> list[Path]:
    """Render every career with default settings. Uses review links only, never the Reddit API."""
    careers_dir = out_dir / "careers"
    careers_dir.mkdir(parents=True, exist_ok=True)
    instructors = load_instructors()
    pages, cards = [], []
    for career in catalog.careers.values():
        roadmap = generate_roadmap(career, catalog)
        reviews = {code: get_reviews(code, fetch=False, instructors=instructors) for code in roadmap.order}
        data = roadmap_to_dict(roadmap, reviews)
        pages.append(render_html(data, careers_dir / f"{career.id}.html", back_link="../index.html"))
        cards.append(_card(data, f"careers/{career.id}.html", career.aliases))

    page = INDEX_TEMPLATE.read_text(encoding="utf-8")
    page = page.replace("__CARDS__", "\n".join(cards)).replace("__YEAR__", html.escape(catalog.catalog_year))
    index = out_dir / "index.html"
    index.write_text(page, encoding="utf-8")
    return [index, *pages]
