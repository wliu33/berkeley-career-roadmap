"""Reddit discussions via the official Reddit API (application-only OAuth).

Requires REDDIT_CLIENT_ID / REDDIT_CLIENT_SECRET (create a free "script" app at
https://www.reddit.com/prefs/apps). Without credentials this module returns ``None`` and the
app shows search links instead. Only titles, links, dates, and scores are stored; theme
counts are computed locally and post bodies are not persisted.
"""

from __future__ import annotations

import os
import time
from datetime import datetime, timezone

import requests

from ..config import USER_AGENT
from .links import search_terms

TOKEN_URL = "https://www.reddit.com/api/v1/access_token"
SEARCH_URL = "https://oauth.reddit.com/r/berkeley/search"

THEMES: dict[str, tuple[str, ...]] = {
    "workload": ("workload", "hours a week", "time consuming", "time-consuming", "busy", "heavy"),
    "difficulty": ("hard", "difficult", "brutal", "easy", "manageable", "challenging"),
    "exams": ("midterm", "final", "exam", "mt1", "mt2"),
    "projects": ("project", "proj", "homework", "hw"),
    "teaching": ("lecture", "professor", "prof ", "discussion", "ta ", "office hours"),
    "grading": ("curve", "grade", "bins", "clobber"),
}

_token: tuple[str, float] | None = None


def credentials_available() -> bool:
    return bool(os.environ.get("REDDIT_CLIENT_ID") and os.environ.get("REDDIT_CLIENT_SECRET"))


def _get_token(session: requests.Session) -> str:
    global _token
    if _token and _token[1] > time.time() + 60:
        return _token[0]
    resp = session.post(
        TOKEN_URL,
        auth=(os.environ["REDDIT_CLIENT_ID"], os.environ["REDDIT_CLIENT_SECRET"]),
        data={"grant_type": "client_credentials"},
        headers={"User-Agent": os.environ.get("REDDIT_USER_AGENT", USER_AGENT)},
        timeout=15,
    )
    resp.raise_for_status()
    body = resp.json()
    _token = (body["access_token"], time.time() + float(body.get("expires_in", 3600)))
    return _token[0]


def count_themes(texts: list[str]) -> dict[str, int]:
    """How many of the given posts mention each theme (keyword heuristic)."""
    counts = {k: 0 for k in THEMES}
    for text in texts:
        low = f" {text.lower()} "
        for theme, words in THEMES.items():
            if any(w in low for w in words):
                counts[theme] += 1
    return {k: v for k, v in counts.items() if v}


def fetch_discussions(code: str, limit: int = 8, session: requests.Session | None = None) -> dict | None:
    """Search r/berkeley for a course. Returns None when no credentials are configured."""
    if not credentials_available():
        return None
    session = session or requests.Session()
    token = _get_token(session)
    query = " OR ".join(f'"{t}"' for t in search_terms(code))
    resp = session.get(
        SEARCH_URL,
        params={"q": query, "restrict_sr": 1, "sort": "relevance", "t": "all", "limit": limit},
        headers={"Authorization": f"bearer {token}", "User-Agent": os.environ.get("REDDIT_USER_AGENT", USER_AGENT)},
        timeout=15,
    )
    resp.raise_for_status()
    time.sleep(1.0)  # stay well under Reddit's rate limits
    posts, texts = [], []
    for child in resp.json().get("data", {}).get("children", []):
        d = child.get("data", {})
        posts.append({
            "title": d.get("title", ""),
            "url": "https://www.reddit.com" + d.get("permalink", ""),
            "created": datetime.fromtimestamp(d.get("created_utc", 0), tz=timezone.utc).date().isoformat(),
            "score": d.get("score", 0),
            "num_comments": d.get("num_comments", 0),
        })
        texts.append(f"{d.get('title', '')} {d.get('selftext', '')}")
    return {"source": "Reddit r/berkeley (official API)", "query": query, "posts": posts,
            "themes": count_themes(texts), "sample_size": len(texts)}
