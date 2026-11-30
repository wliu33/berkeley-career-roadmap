"""Parse and evaluate AND/OR prerequisite expressions.

Grammar (``and`` binds tighter than ``or``)::

    expr   := term ("or" term)*
    term   := factor ("and" factor)*
    factor := "(" expr ")" | COURSE ["*"]

A trailing ``*`` marks a course that may be taken concurrently.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable, Union

COURSE_RE = r"[A-Z][A-Z&]*\s+[A-Z]{0,2}\d+[A-Z]{0,3}"
TOKEN_RE = re.compile(
    rf"\s*(?:(?P<lp>\()|(?P<rp>\))|(?P<and>and\b)|(?P<or>or\b)|(?P<course>{COURSE_RE})(?P<star>\*)?)",
    re.IGNORECASE,
)


class PrerequisiteParseError(ValueError):
    pass


def normalize_code(code: str) -> str:
    return re.sub(r"\s+", " ", code.strip()).upper()


@dataclass(frozen=True)
class CourseRef:
    code: str
    concurrent: bool = False

    def courses(self) -> set[str]:
        return {self.code}

    def refs(self) -> list["CourseRef"]:
        return [self]

    def is_satisfied(self, completed: set[str], in_progress: set[str] = frozenset()) -> bool:
        return self.code in completed or (self.concurrent and self.code in in_progress)

    def to_text(self) -> str:
        return self.code + (" (concurrent OK)" if self.concurrent else "")

    def or_groups(self) -> list["Or"]:
        return []


@dataclass(frozen=True)
class And:
    items: tuple["Node", ...]

    def courses(self) -> set[str]:
        return set().union(*(i.courses() for i in self.items))

    def refs(self) -> list[CourseRef]:
        return [r for i in self.items for r in i.refs()]

    def is_satisfied(self, completed: set[str], in_progress: set[str] = frozenset()) -> bool:
        return all(i.is_satisfied(completed, in_progress) for i in self.items)

    def to_text(self) -> str:
        return " AND ".join(_wrap(i) for i in self.items)

    def or_groups(self) -> list["Or"]:
        return [g for i in self.items for g in i.or_groups()]


@dataclass(frozen=True)
class Or:
    items: tuple["Node", ...]

    def courses(self) -> set[str]:
        return set().union(*(i.courses() for i in self.items))

    def refs(self) -> list[CourseRef]:
        return [r for i in self.items for r in i.refs()]

    def is_satisfied(self, completed: set[str], in_progress: set[str] = frozenset()) -> bool:
        return any(i.is_satisfied(completed, in_progress) for i in self.items)

    def to_text(self) -> str:
        return " OR ".join(_wrap(i) for i in self.items)

    def or_groups(self) -> list["Or"]:
        return [self] + [g for i in self.items for g in i.or_groups()]


Node = Union[CourseRef, And, Or]


def _wrap(node: Node) -> str:
    return f"({node.to_text()})" if isinstance(node, (And, Or)) else node.to_text()


def parse(expression: str | None) -> Node | None:
    """Parse an expression string. Returns ``None`` for empty / null prerequisites."""
    if expression is None or not str(expression).strip():
        return None
    tokens = _tokenize(str(expression))
    parser = _Parser(tokens, expression)
    node = parser.expr()
    if parser.pos != len(tokens):
        raise PrerequisiteParseError(f"Unexpected token {tokens[parser.pos]!r} in {expression!r}")
    return node


def _tokenize(text: str) -> list[tuple[str, str]]:
    tokens: list[tuple[str, str]] = []
    pos = 0
    text = text.rstrip()
    while pos < len(text):
        m = TOKEN_RE.match(text, pos)
        if not m or m.end() == pos:
            raise PrerequisiteParseError(f"Cannot parse {text[pos:]!r} in {text!r}")
        pos = m.end()
        if m.group("lp"):
            tokens.append(("(", "("))
        elif m.group("rp"):
            tokens.append((")", ")"))
        elif m.group("and"):
            tokens.append(("and", "and"))
        elif m.group("or"):
            tokens.append(("or", "or"))
        else:
            tokens.append(("course", normalize_code(m.group("course")) + ("*" if m.group("star") else "")))
    return tokens


class _Parser:
    def __init__(self, tokens: list[tuple[str, str]], source: str):
        self.tokens = tokens
        self.pos = 0
        self.source = source

    def _peek(self) -> str | None:
        return self.tokens[self.pos][0] if self.pos < len(self.tokens) else None

    def expr(self) -> Node:
        items = [self.term()]
        while self._peek() == "or":
            self.pos += 1
            items.append(self.term())
        return items[0] if len(items) == 1 else Or(tuple(items))

    def term(self) -> Node:
        items = [self.factor()]
        while self._peek() == "and":
            self.pos += 1
            items.append(self.factor())
        return items[0] if len(items) == 1 else And(tuple(items))

    def factor(self) -> Node:
        kind = self._peek()
        if kind == "(":
            self.pos += 1
            node = self.expr()
            if self._peek() != ")":
                raise PrerequisiteParseError(f"Missing ')' in {self.source!r}")
            self.pos += 1
            return node
        if kind == "course":
            value = self.tokens[self.pos][1]
            self.pos += 1
            return CourseRef(value.rstrip("*"), concurrent=value.endswith("*"))
        raise PrerequisiteParseError(f"Expected a course or '(' in {self.source!r}")


def choose(node: Node | None, preferred: Iterable[str] = ()) -> list[CourseRef]:
    """Pick one concrete set of prerequisite courses that satisfies ``node``.

    For each OR, prefer the alternative that is already fully in ``preferred`` (courses the
    student plans to take anyway); otherwise the one adding the fewest new courses; ties keep
    the order listed in the catalog.
    """
    if node is None:
        return []
    preferred = set(preferred)
    if isinstance(node, CourseRef):
        return [node]
    if isinstance(node, And):
        out: list[CourseRef] = []
        for item in node.items:
            for ref in choose(item, preferred | {r.code for r in out}):
                if ref.code not in {r.code for r in out}:
                    out.append(ref)
        return out
    best: list[CourseRef] | None = None
    best_score: tuple[int, int] | None = None
    for item in node.items:
        picked = choose(item, preferred)
        new = sum(1 for r in picked if r.code not in preferred)
        score = (new, len(picked))
        if best_score is None or score < best_score:
            best, best_score = picked, score
    return best or []
