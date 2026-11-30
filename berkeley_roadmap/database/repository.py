"""SQLite persistence: load a validated Catalog into the DB and read it back."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

from ..config import DB_PATH
from ..models import Career, CareerCourse, CareerMajor, Catalog, Course, Major, Requirement
from ..prerequisites.expression import parse

SCHEMA_PATH = Path(__file__).with_name("schema.sql")


@contextmanager
def connect(db_path: Path = DB_PATH) -> Iterator[sqlite3.Connection]:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        conn.executescript(SCHEMA_PATH.read_text())
        yield conn
        conn.commit()
    finally:
        conn.close()


def write_catalog(catalog: Catalog, db_path: Path = DB_PATH) -> dict[str, int]:
    """Replace the DB contents with ``catalog`` (the "load" half of the ETL)."""
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with connect(db_path) as conn:
        for table in ("courses", "prerequisite_edges", "sources", "majors", "major_requirements",
                      "careers", "career_majors", "career_courses"):
            conn.execute(f"DELETE FROM {table}")
        for c in catalog.courses.values():
            conn.execute(
                "INSERT INTO courses VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (c.code, c.catalog_year, c.title, c.units, c.department, c.description, c.level,
                 c.prerequisites, c.prerequisites_note, json.dumps(c.cross_listed), c.verification, c.catalog_id),
            )
            node = parse(c.prerequisites)
            if node:
                alt = {x for g in node.or_groups() for x in g.courses()}
                for ref in node.refs():
                    conn.execute(
                        "INSERT OR REPLACE INTO prerequisite_edges VALUES (?,?,?,?,?)",
                        (c.code, ref.code, c.catalog_year, int(ref.concurrent), int(ref.code in alt)),
                    )
            for url in c.sources or [c.catalog_url]:
                conn.execute("INSERT OR REPLACE INTO sources VALUES (?,?,?,?,?)",
                             ("course", c.code, c.catalog_year, url, c.retrieved_at))
        for m in catalog.majors.values():
            conn.execute("INSERT INTO majors VALUES (?,?,?,?,?)", (m.id, m.name, m.college, m.notes, m.verification))
            for pos, req in enumerate(m.requirements):
                for oi, opt in enumerate(req.options):
                    for code in opt:
                        conn.execute("INSERT INTO major_requirements VALUES (?,?,?,?,?)", (m.id, pos, req.label, oi, code))
        for k in catalog.careers.values():
            conn.execute("INSERT INTO careers VALUES (?,?,?,?,?,?)",
                         (k.id, k.name, json.dumps(k.aliases), k.pathway, k.summary,
                          json.dumps(k.professional_school) if k.professional_school else None))
            for pos, cm in enumerate(k.majors):
                conn.execute("INSERT INTO career_majors VALUES (?,?,?,?,?)", (k.id, cm.major_id, pos, cm.fit, cm.why))
            for pos, cc in enumerate(k.courses):
                conn.execute("INSERT INTO career_courses VALUES (?,?,?,?,?)", (k.id, cc.code, pos, cc.role, cc.why))
        conn.execute("INSERT OR REPLACE INTO metadata VALUES ('ingested_at', ?)", (now,))
        conn.execute("INSERT OR REPLACE INTO metadata VALUES ('catalog_year', ?)", (catalog.catalog_year,))
        counts = {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                  for t in ("courses", "prerequisite_edges", "majors", "careers")}
    return counts


def available_catalog_years(db_path: Path = DB_PATH) -> list[str]:
    with connect(db_path) as conn:
        return [r[0] for r in conn.execute("SELECT DISTINCT catalog_year FROM courses ORDER BY 1")]


def read_catalog(db_path: Path = DB_PATH, catalog_year: str | None = None) -> Catalog:
    with connect(db_path) as conn:
        years = [r[0] for r in conn.execute("SELECT DISTINCT catalog_year FROM courses ORDER BY 1")]
        if not years:
            raise LookupError("Database is empty. Run `python main.py ingest` first.")
        year = catalog_year or years[-1]
        if year not in years:
            raise LookupError(f"Catalog year {year!r} not in database (available: {', '.join(years)})")
        sources: dict[str, list[tuple[str, str | None]]] = {}
        for r in conn.execute("SELECT entity_id, url, retrieved_at FROM sources WHERE entity_type='course' AND catalog_year=?", (year,)):
            sources.setdefault(r["entity_id"], []).append((r["url"], r["retrieved_at"]))
        courses = {}
        for r in conn.execute("SELECT * FROM courses WHERE catalog_year=?", (year,)):
            src = sources.get(r["code"], [])
            courses[r["code"]] = Course(
                code=r["code"], title=r["title"], units=r["units"], department=r["department"],
                description=r["description"] or "", level=r["level"] or "", prerequisites=r["prerequisites"],
                prerequisites_note=r["prerequisites_note"], cross_listed=json.loads(r["cross_listed"] or "[]"),
                catalog_year=r["catalog_year"], verification=r["verification"], catalog_id=r["catalog_id"],
                sources=[u for u, _ in src], retrieved_at=next((t for _, t in src if t), None),
            )
        majors = {}
        for r in conn.execute("SELECT * FROM majors"):
            reqs: dict[int, Requirement] = {}
            rows = conn.execute("SELECT * FROM major_requirements WHERE major_id=? ORDER BY position, option_index", (r["id"],))
            for q in rows:
                req = reqs.setdefault(q["position"], Requirement(q["label"], []))
                while len(req.options) <= q["option_index"]:
                    req.options.append([])
                req.options[q["option_index"]].append(q["course_code"])
            majors[r["id"]] = Major(r["id"], r["name"], r["college"] or "", [reqs[k] for k in sorted(reqs)],
                                    r["notes"] or "", r["verification"])
        careers = {}
        for r in conn.execute("SELECT * FROM careers"):
            cms = [CareerMajor(q["major_id"], q["fit"], q["why"] or "") for q in
                   conn.execute("SELECT * FROM career_majors WHERE career_id=? ORDER BY position", (r["id"],))]
            ccs = [CareerCourse(q["course_code"], q["role"], q["why"] or "") for q in
                   conn.execute("SELECT * FROM career_courses WHERE career_id=? ORDER BY position", (r["id"],))]
            careers[r["id"]] = Career(r["id"], r["name"], json.loads(r["aliases"] or "[]"), r["pathway"] or "direct",
                                      r["summary"] or "", cms, ccs,
                                      json.loads(r["professional_school"]) if r["professional_school"] else None)
    return Catalog(courses=courses, majors=majors, careers=careers, catalog_year=year)


def get_cached_reviews(course_code: str, source: str, db_path: Path = DB_PATH) -> tuple[str, dict] | None:
    with connect(db_path) as conn:
        row = conn.execute("SELECT fetched_at, payload FROM review_cache WHERE course_code=? AND source=?",
                           (course_code, source)).fetchone()
    return (row["fetched_at"], json.loads(row["payload"])) if row else None


def put_cached_reviews(course_code: str, source: str, payload: dict, db_path: Path = DB_PATH) -> None:
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with connect(db_path) as conn:
        conn.execute("INSERT OR REPLACE INTO review_cache VALUES (?,?,?,?)", (course_code, source, now, json.dumps(payload)))
