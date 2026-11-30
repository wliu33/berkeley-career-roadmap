"""Search links for student-review sources. These never fabricate content: they point the
user at the original discussions and rating pages."""

from __future__ import annotations

import re
from urllib.parse import quote_plus

# Common shorthand students use on Reddit.
_DEPT_NICKNAMES = {
    "COMPSCI": "CS",
    "MCELLBI": "MCB",
    "INTEGBI": "IB",
    "BIOLOGY": "Bio",
    "PUBHLTH": "PH",
    "NUSCTX": "NST",
    "ELENG": "EE",
}
_ACRONYMS = {"EECS", "UGBA", "INFO"}


def search_terms(code: str) -> list[str]:
    """Names students actually use, e.g. 'DATA C100' -> ['Data 100', 'DATA C100']."""
    dept, _, num = code.partition(" ")
    nick = _DEPT_NICKNAMES.get(dept, dept if dept in _ACRONYMS else dept.title())
    bare = re.sub(r"^C(?=\d)", "", num)  # cross-listed prefix: C100 -> 100
    terms = [f"{nick} {bare}"]
    if code not in terms:
        terms.append(code)
    return terms


def reddit_search_url(code: str) -> str:
    q = " OR ".join(f'"{t}"' for t in search_terms(code))
    return f"https://www.reddit.com/r/berkeley/search/?q={quote_plus(q)}&restrict_sr=1"


def class_schedule_url(code: str) -> str:
    """Berkeley class schedule search: shows who teaches a course in a given term."""
    return f"https://classes.berkeley.edu/search/class?search={quote_plus(code)}"


def rmp_professor_url(name: str) -> str:
    return f"https://www.ratemyprofessors.com/search/professors?q={quote_plus(name)}"


RMP_SCHOOL_SEARCH = "https://www.ratemyprofessors.com/search/schools?q=UC%20Berkeley"
BERKELEYTIME_URL = "https://berkeleytime.com/catalog"
