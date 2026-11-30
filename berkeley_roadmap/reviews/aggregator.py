"""Combine review sources for a course, degrading gracefully when data is unavailable."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

from ..config import DATA_DIR
from ..database import repository
from . import links, reddit

CACHE_TTL = timedelta(days=7)
INSTRUCTORS_PATH = DATA_DIR / "instructors.yaml"


@dataclass
class CourseReviews:
    code: str
    reddit_search_url: str
    class_schedule_url: str
    rmp_school_url: str
    berkeleytime_url: str
    instructors: list[dict] = field(default_factory=list)  # {name, term, source, rmp_url}
    discussions: dict | None = None  # Reddit API payload (+ fetched_at)
    note: str = ""

    def to_dict(self) -> dict:
        return self.__dict__.copy()


def load_instructors(path: Path = INSTRUCTORS_PATH) -> dict[str, list[dict]]:
    if not path.exists():
        return {}
    doc = yaml.safe_load(path.read_text()) or {}
    return {k.upper(): v for k, v in (doc.get("courses") or {}).items()}


def get_reviews(code: str, fetch: bool = False, db_path=None, instructors: dict | None = None) -> CourseReviews:
    instructors = load_instructors() if instructors is None else instructors
    result = CourseReviews(
        code=code,
        reddit_search_url=links.reddit_search_url(code),
        class_schedule_url=links.class_schedule_url(code),
        rmp_school_url=links.RMP_SCHOOL_SEARCH,
        berkeleytime_url=links.BERKELEYTIME_URL,
        instructors=[{**i, "rmp_url": links.rmp_professor_url(i["name"])} for i in instructors.get(code, [])],
    )
    kwargs = {"db_path": db_path} if db_path else {}
    cached = repository.get_cached_reviews(code, "reddit", **kwargs)
    if cached:
        fetched_at, payload = cached
        fresh = datetime.now(timezone.utc) - datetime.fromisoformat(fetched_at) < CACHE_TTL
        if fresh or not fetch:
            result.discussions = {**payload, "fetched_at": fetched_at}
            return result
    if fetch:
        try:
            payload = reddit.fetch_discussions(code)
        except Exception as exc:  # network/API errors must never break the roadmap
            result.note = f"Reddit lookup failed ({type(exc).__name__}); showing search link instead."
            return result
        if payload is None:
            result.note = "Reddit API credentials not configured; showing search link instead."
        else:
            repository.put_cached_reviews(code, "reddit", payload, **kwargs)
            result.discussions = {**payload, "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    return result
