"""Serialize a Roadmap to plain JSON-able data (used by the HTML view and `--json`)."""

from __future__ import annotations

from datetime import datetime, timezone

from ..prerequisites.expression import parse
from ..reviews.aggregator import CourseReviews
from .generator import Roadmap


def roadmap_to_dict(rm: Roadmap, reviews: dict[str, CourseReviews] | None = None) -> dict:
    reviews = reviews or {}
    courses = []
    for code in rm.order:
        rc = rm.courses[code]
        c = rc.course
        node = parse(c.prerequisites)
        courses.append({
            "code": code,
            "title": c.title,
            "units": c.units,
            "department": c.department,
            "description": c.description,
            "level": rc.level,
            "stage": rc.stage,
            "term": rc.term,
            "role": rc.role,
            "why": rc.why,
            "prereq_expression": node.to_text() if node else "None",
            "prereq_note": c.prerequisites_note,
            "chosen_prereqs": rc.chosen_prereqs,
            "concurrent_prereqs": rc.concurrent_prereqs,
            "external_prereqs": rc.external_prereqs,
            "unlocks": rc.unlocks,
            "cross_listed": c.cross_listed,
            "majors": [{"major": m.major_name, "requirement": m.requirement, "required": m.required} for m in rc.major_links],
            "verification": c.verification,
            "catalog_url": c.catalog_url,
            "sources": c.sources,
            "retrieved_at": c.retrieved_at,
            "reviews": reviews[code].to_dict() if code in reviews else None,
        })
    edges = [{"from": u, "to": v, "concurrent": bool(d.get("concurrent"))} for u, v, d in rm.graph.edges(data=True)]
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "catalog_year": rm.catalog_year,
        "career": {
            "id": rm.career.id,
            "name": rm.career.name,
            "summary": rm.career.summary,
            "pathway": rm.career.pathway,
            "professional_school": rm.career.professional_school,
        },
        "majors": [{
            "name": m.major.name, "college": m.major.college, "fit": m.fit, "why": m.why,
            "covered": m.covered, "missing": m.missing, "notes": m.major.notes,
            "url": m.major.catalog_url, "verification": m.major.verification,
        } for m in rm.majors],
        "courses": courses,
        "edges": edges,
        "terms": rm.terms,
        "alternatives": [{"courses": a.courses, "options": a.options, "chosen": a.chosen} for a in rm.alternatives],
        "warnings": rm.warnings,
        "total_units": sum((rm.courses[c].course.units or 0) for c in rm.order),
    }
