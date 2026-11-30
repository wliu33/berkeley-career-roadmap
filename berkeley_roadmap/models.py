"""Core domain models shared across modules."""

from __future__ import annotations

from dataclasses import dataclass, field
from urllib.parse import quote

from .config import CATALOG_BASE_URL


@dataclass
class Course:
    code: str
    title: str
    units: float | None
    department: str
    description: str = ""
    level: str = ""  # "lower" | "upper"
    prerequisites: str | None = None  # expression string, see data/README.md
    prerequisites_note: str | None = None
    cross_listed: list[str] = field(default_factory=list)
    catalog_year: str = ""
    verification: str = "unverified"
    sources: list[str] = field(default_factory=list)
    retrieved_at: str | None = None
    catalog_id: str | None = None

    @property
    def catalog_url(self) -> str:
        if self.catalog_id:
            return f"{CATALOG_BASE_URL}/courses/{self.catalog_id}"
        return f"{CATALOG_BASE_URL}/courses?search={quote(self.code)}"

    @property
    def is_verified(self) -> bool:
        return self.verification == "verified"


@dataclass
class Requirement:
    label: str
    # Each option is a list of course codes that must all be taken.
    options: list[list[str]]

    def course_codes(self) -> set[str]:
        return {c for opt in self.options for c in opt}


@dataclass
class Major:
    id: str
    name: str
    college: str
    requirements: list[Requirement]
    notes: str = ""
    verification: str = "unverified"

    @property
    def catalog_url(self) -> str:
        name = self.name.split(",")[0]
        return f"{CATALOG_BASE_URL}/programs?search={quote(name)}"

    def requirement_for(self, code: str) -> Requirement | None:
        for req in self.requirements:
            if code in req.course_codes():
                return req
        return None


@dataclass
class CareerMajor:
    major_id: str
    fit: str  # primary | secondary
    why: str


@dataclass
class CareerCourse:
    code: str
    role: str  # core | recommended | elective
    why: str


@dataclass
class Career:
    id: str
    name: str
    aliases: list[str]
    pathway: str  # direct | pre-professional
    summary: str
    majors: list[CareerMajor]
    courses: list[CareerCourse]
    professional_school: dict | None = None


@dataclass
class Catalog:
    """Everything loaded from the database (or seed files)."""

    courses: dict[str, Course]
    majors: dict[str, Major]
    careers: dict[str, Career]
    catalog_year: str
