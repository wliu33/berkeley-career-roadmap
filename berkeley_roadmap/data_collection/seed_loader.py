"""Load and validate the curated YAML seed data (the "extract + validate" half of the ETL)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

from ..config import COURSES_DIR, DATA_DIR, DEFAULT_CATALOG_YEAR
from ..models import Career, CareerCourse, CareerMajor, Catalog, Course, Major, Requirement
from ..prerequisites.expression import PrerequisiteParseError, normalize_code, parse
from .overrides import apply_overrides, load_overrides

VALID_ROLES = {"core", "recommended", "elective"}
VALID_FITS = {"primary", "secondary"}
CAREER_COURSE_KEYS = {"code", "role", "why"}


@dataclass
class ValidationReport:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def _read_yaml(path: Path) -> dict:
    with path.open() as fh:
        return yaml.safe_load(fh) or {}


def load_courses(courses_dir: Path = COURSES_DIR, report: ValidationReport | None = None) -> dict[str, Course]:
    report = report or ValidationReport()
    courses: dict[str, Course] = {}
    for path in sorted(courses_dir.glob("*.yaml")):
        doc = _read_yaml(path)
        dept = doc.get("department", "")
        year = str(doc.get("catalog_year", DEFAULT_CATALOG_YEAR))
        for raw in doc.get("courses", []):
            code = normalize_code(raw["code"])
            if code in courses:
                report.errors.append(f"{path.name}: duplicate course {code}")
                continue
            prereq = raw.get("prerequisites")
            try:
                parse(prereq)
            except PrerequisiteParseError as exc:
                report.errors.append(f"{path.name}: {code}: {exc}")
            courses[code] = Course(
                code=code,
                title=raw["title"],
                units=raw.get("units"),
                department=raw.get("department", dept),
                description=(raw.get("description") or "").strip(),
                level=raw.get("level", ""),
                prerequisites=prereq,
                prerequisites_note=raw.get("prerequisites_note"),
                cross_listed=[normalize_code(c) for c in raw.get("cross_listed", [])],
                catalog_year=str(raw.get("catalog_year", year)),
                verification=raw.get("verification", "unverified"),
                sources=raw.get("sources", []),
                retrieved_at=raw.get("retrieved_at"),
                catalog_id=str(raw["catalog_id"]) if raw.get("catalog_id") else None,
            )
    for course in courses.values():
        node = parse(course.prerequisites) if course.prerequisites else None
        if node:
            for ref in sorted(node.courses() - courses.keys()):
                report.warnings.append(f"{course.code}: prerequisite {ref} is not in the database")
    return courses


def _parse_requirements(raw_reqs: list[dict]) -> list[Requirement]:
    reqs = []
    for raw in raw_reqs:
        options = []
        for opt in raw["one_of"]:
            options.append([normalize_code(c) for c in (opt if isinstance(opt, list) else [opt])])
        reqs.append(Requirement(label=raw["label"], options=options))
    return reqs


def load_majors(path: Path = DATA_DIR / "majors.yaml") -> dict[str, Major]:
    doc = _read_yaml(path)
    return {
        m["id"]: Major(
            id=m["id"],
            name=m["name"],
            college=m.get("college", ""),
            requirements=_parse_requirements(m.get("requirements", [])),
            notes=(m.get("notes") or "").strip(),
            verification=m.get("verification", "unverified"),
        )
        for m in doc.get("majors", [])
    }


def load_careers(path: Path = DATA_DIR / "careers.yaml") -> dict[str, Career]:
    doc = _read_yaml(path)
    careers = {}
    for c in doc.get("careers", []):
        for x in c.get("courses", []):
            extra = set(x) - CAREER_COURSE_KEYS
            if extra:
                # Usually an unquoted comma inside a YAML flow mapping split the text.
                raise ValueError(f"career {c['id']}: course {x.get('code')} has unexpected keys {sorted(extra)}; "
                                 "quote values that contain commas")
        careers[c["id"]] = Career(
            id=c["id"],
            name=c["name"],
            aliases=c.get("aliases", []),
            pathway=c.get("pathway", "direct"),
            summary=(c.get("summary") or "").strip(),
            majors=[CareerMajor(m["id"], m.get("fit", "secondary"), m.get("why", "")) for m in c.get("majors", [])],
            courses=[CareerCourse(normalize_code(x["code"]), x.get("role", "recommended"), x.get("why", "")) for x in c.get("courses", [])],
            professional_school=c.get("professional_school"),
        )
    return careers


def load_seed(data_dir: Path = DATA_DIR) -> tuple[Catalog, ValidationReport]:
    report = ValidationReport()
    courses = load_courses(data_dir / "courses", report)
    apply_overrides(courses, load_overrides(data_dir / "catalog_overrides.yaml"))
    majors = load_majors(data_dir / "majors.yaml")
    careers = load_careers(data_dir / "careers.yaml")

    for major in majors.values():
        for req in major.requirements:
            for code in sorted(req.course_codes() - courses.keys()):
                report.errors.append(f"major {major.id}: requirement course {code} not in database")
    for career in careers.values():
        seen = set()
        for cm in career.majors:
            if cm.major_id not in majors:
                report.errors.append(f"career {career.id}: unknown major {cm.major_id}")
            if cm.fit not in VALID_FITS:
                report.errors.append(f"career {career.id}: invalid fit {cm.fit!r}")
        for cc in career.courses:
            if cc.code not in courses:
                report.errors.append(f"career {career.id}: course {cc.code} not in database")
            if cc.role not in VALID_ROLES:
                report.errors.append(f"career {career.id}: invalid role {cc.role!r} for {cc.code}")
            if cc.code in seen:
                report.errors.append(f"career {career.id}: duplicate course {cc.code}")
            seen.add(cc.code)
            if not cc.why:
                report.warnings.append(f"career {career.id}: {cc.code} has no 'why'")

    years = {c.catalog_year for c in courses.values()}
    catalog_year = sorted(years)[-1] if years else DEFAULT_CATALOG_YEAR
    return Catalog(courses=courses, majors=majors, careers=careers, catalog_year=catalog_year), report
