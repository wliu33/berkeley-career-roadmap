"""Fetch course records from the official UC Berkeley catalog.

The public catalog at undergraduate.catalog.berkeley.edu (robots.txt: ``Allow: /``) renders
each course at ``/courses/<catalog id>``. The page's data is served as a Nuxt payload
(``/courses/<id>/_payload.json``) encoded with *devalue*: a flat JSON array where objects
reference other entries by index. This module decodes that payload and extracts the course.

Find a course's catalog id by searching the catalog website: the id is the number in the
course page URL, e.g. https://undergraduate.catalog.berkeley.edu/courses/1627491.

Requests are rate-limited and identify this tool via its User-Agent.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

import requests

from ..config import CATALOG_BASE_URL, USER_AGENT

_WRAPPERS = {"Reactive", "ShallowReactive", "Ref", "ShallowRef", "NuxtError"}
_MIN_INTERVAL_S = 1.5
_last_request = 0.0


@dataclass
class OfficialCourse:
    catalog_id: str
    code: str
    subject: str
    number: str
    title: str
    description: str
    units_min: float | None
    units_max: float | None
    requisites: list[dict[str, str]] = field(default_factory=list)  # [{"type":..., "text":...}]
    url: str = ""
    retrieved_at: str = ""

    @property
    def display_code(self) -> str:
        return f"{self.subject} {self.number}"

    @property
    def units_text(self) -> str:
        if self.units_min is None:
            return "?"
        if self.units_max is None or self.units_max == self.units_min:
            return f"{self.units_min:g}"
        return f"{self.units_min:g}-{self.units_max:g}"


def decode_devalue(data: list) -> Any:
    """Decode a Nuxt *devalue* payload (flat array with index references)."""
    memo: dict[int, Any] = {}

    def resolve(i: int) -> Any:
        if i in memo:
            return memo[i]
        if i < 0:
            return None
        v = data[i]
        if isinstance(v, list):
            if v and isinstance(v[0], str) and v[0] in _WRAPPERS:
                out = resolve(v[1]) if len(v) > 1 else None
            elif v and isinstance(v[0], str) and v[0] in {"Set", "Map", "Date", "EmptyRef", "EmptyShallowRef", "BigInt", "RegExp"}:
                out = v  # rare special types: keep raw
            else:
                out = []
                memo[i] = out
                out.extend(resolve(x) if isinstance(x, int) else x for x in v)
                return out
        elif isinstance(v, dict):
            out = {}
            memo[i] = out
            for k, x in v.items():
                out[k] = resolve(x) if isinstance(x, int) and not isinstance(x, bool) else x
            return out
        else:
            out = v
        memo[i] = out
        return out

    return resolve(0)


def _find_course(obj: Any, depth: int = 0) -> dict | None:
    if depth > 12:
        return None
    if isinstance(obj, dict):
        if "requisites" in obj and "subjectCode" in obj and "courseNumber" in obj:
            return obj
        for v in obj.values():
            found = _find_course(v, depth + 1)
            if found:
                return found
    elif isinstance(obj, list):
        for v in obj:
            found = _find_course(v, depth + 1)
            if found:
                return found
    return None


def _requisite_texts(requisites: Any) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    if not isinstance(requisites, dict):
        return out
    for block in requisites.get("requisitesSimple") or []:
        if not isinstance(block, dict) or block.get("showInCatalog") is False:
            continue
        for rule in block.get("rules") or []:
            if not isinstance(rule, dict):
                continue
            value = rule.get("value")
            if isinstance(value, str) and value.strip():
                text = value.strip()
            else:
                # Structured rule: surface any course codes it mentions.
                codes = sorted(set(re.findall(r"\b[A-Z][A-Z&]{1,9}\s?[A-Z]?\d{1,3}[A-Z]{0,3}\b", repr(value))))
                text = ("Course rule: " + ", ".join(codes)) if codes else f"Structured rule ({rule.get('condition', '?')})"
            out.append({"type": str(block.get("type") or block.get("name") or "Requirement"), "text": text})
    return out


def parse_course_payload(payload: list, catalog_id: str) -> OfficialCourse:
    root = decode_devalue(payload)
    course = _find_course(root)
    if not course:
        raise ValueError(f"No course record found in catalog payload for id {catalog_id}")
    hours = ((course.get("credits") or {}).get("creditHours") or {})
    umin = hours.get("min", hours.get("value"))
    umax = hours.get("max", umin)
    return OfficialCourse(
        catalog_id=str(catalog_id),
        code=str(course.get("code", "")),
        subject=str(course.get("subjectCode", "")),
        number=str(course.get("courseNumber", "")),
        title=str(course.get("longName") or course.get("name") or ""),
        description=re.sub(r"\s+", " ", str(course.get("description") or "")).strip(),
        units_min=float(umin) if isinstance(umin, (int, float)) else None,
        units_max=float(umax) if isinstance(umax, (int, float)) else None,
        requisites=_requisite_texts(course.get("requisites")),
        url=f"{CATALOG_BASE_URL}/courses/{catalog_id}",
        retrieved_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
    )


def fetch_course(catalog_id: str, session: requests.Session | None = None, timeout: float = 20) -> OfficialCourse:
    """Fetch one course from the official catalog (rate-limited)."""
    global _last_request
    if not re.fullmatch(r"\d{3,10}", str(catalog_id)):
        raise ValueError("catalog id must be the numeric id from the catalog course URL")
    wait = _MIN_INTERVAL_S - (time.monotonic() - _last_request)
    if wait > 0:
        time.sleep(wait)
    session = session or requests.Session()
    resp = session.get(f"{CATALOG_BASE_URL}/courses/{catalog_id}/_payload.json",
                       headers={"User-Agent": USER_AGENT, "Accept": "application/json"}, timeout=timeout)
    _last_request = time.monotonic()
    resp.raise_for_status()
    return parse_course_payload(resp.json(), catalog_id)
