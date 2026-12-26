"""Static roadmap images: a self-drawn layered SVG (no system dependencies) and a Graphviz
DOT file, rendered to PNG/SVG when the `dot` binary is installed."""

from __future__ import annotations

import html
import shutil
import subprocess
import textwrap
from pathlib import Path

from ..roadmap.generator import STAGES, Roadmap

BLUE, INK, MUTED, EDGE = "#2563eb", "#171717", "#525252", "#8a8a8a"
ROLE_STYLE = {
    "core": {"fill": BLUE, "stroke": BLUE, "text": "#ffffff", "width": 1.5, "dash": ""},
    "recommended": {"fill": "#eff6ff", "stroke": BLUE, "text": INK, "width": 2, "dash": ""},
    "prerequisite": {"fill": "#ffffff", "stroke": "#737373", "text": INK, "width": 1.5, "dash": ""},
    "elective": {"fill": "#ffffff", "stroke": "#737373", "text": INK, "width": 2, "dash": "6 4"},
}


def layered_positions(rm: Roadmap, col_w: int = 230, gap_x: int = 80, node_h: int = 76, gap_y: int = 22,
                      top: int = 124, left: int = 30) -> dict[str, tuple[int, int]]:
    stages = [s for s in STAGES if any(rm.courses[c].stage == s for c in rm.order)]
    cols: dict[str, list[str]] = {s: [c for c in rm.order if rm.courses[c].stage == s] for s in stages}
    pos: dict[str, tuple[int, int]] = {}
    for i, s in enumerate(stages):
        codes = cols[s]
        if i > 0:  # barycenter ordering reduces edge crossings
            def bary(c: str) -> float:
                ys = [pos[p][1] for p in rm.graph.predecessors(c) if p in pos]
                return sum(ys) / len(ys) if ys else 1e9
            codes.sort(key=lambda c: (bary(c), c))
        for j, c in enumerate(codes):
            pos[c] = (left + i * (col_w + gap_x), top + j * (node_h + gap_y))
    return pos


def render_svg(rm: Roadmap, path: Path) -> Path:
    col_w, node_h = 230, 76
    pos = layered_positions(rm, col_w=col_w, node_h=node_h)
    stages = [s for s in STAGES if any(rm.courses[c].stage == s for c in rm.order)]
    width = 30 + len(stages) * (col_w + 80)
    height = max(y for _, y in pos.values()) + node_h + 110
    out: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" '
        'font-family="Inter, Helvetica, Arial, sans-serif">',
        '<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">'
        f'<path d="M0,0 L10,5 L0,10 z" fill="{EDGE}"/></marker></defs>',
        f'<rect width="{width}" height="{height}" fill="#ffffff"/>',
        f'<text x="30" y="40" font-size="24" font-weight="700" fill="{INK}">{html.escape(rm.career.name)}: UC Berkeley Roadmap</text>',
        f'<text x="30" y="64" font-size="13" fill="{MUTED}">{rm.catalog_year} catalog. Arrows go from a prerequisite to the course that needs it. '
        'Dashed arrows can be taken together. Check the official catalog before you plan.</text>',
    ]
    for i, s in enumerate(stages):
        x = 30 + i * (col_w + 80)
        out.append(f'<text x="{x}" y="101" font-size="14" font-weight="700" fill="{INK}">{i + 1}. {html.escape(s)}</text>')
        out.append(f'<rect x="{x}" y="108" width="{col_w}" height="2" fill="{BLUE}"/>')
    for u, v, d in rm.graph.edges(data=True):
        (x1, y1), (x2, y2) = pos[u], pos[v]
        dash = ' stroke-dasharray="5 4"' if d.get("concurrent") else ""
        if x1 == x2:  # same column (concurrent): loop out to the right
            sx, sy, ex, ey = x1 + col_w, y1 + node_h / 2, x2 + col_w, y2 + node_h / 2
            path_d = f"M{sx},{sy} C{sx + 45},{sy} {ex + 45},{ey} {ex + 2},{ey}"
        else:
            sx, sy, ex, ey = x1 + col_w, y1 + node_h / 2, x2, y2 + node_h / 2
            mid = (sx + ex) / 2
            path_d = f"M{sx},{sy} C{mid},{sy} {mid},{ey} {ex - 2},{ey}"
        out.append(f'<path d="{path_d}" fill="none" stroke="{EDGE}" stroke-width="1.4"{dash} marker-end="url(#arrow)"/>')
    for code in rm.order:
        rc = rm.courses[code]
        x, y = pos[code]
        st = ROLE_STYLE[rc.role]
        dash = f' stroke-dasharray="{st["dash"]}"' if st["dash"] else ""
        title = textwrap.wrap(rc.course.title, 32, max_lines=2, placeholder="…")
        out.append(f'<g><title>{html.escape(code)}: {html.escape(rc.course.title)}: {html.escape(rc.why)}</title>')
        out.append(f'<rect x="{x}" y="{y}" width="{col_w}" height="{node_h}" rx="8" fill="{st["fill"]}" '
                   f'stroke="{st["stroke"]}" stroke-width="{st["width"]}"{dash}/>')
        out.append(f'<text x="{x + 12}" y="{y + 23}" font-size="14" font-weight="700" fill="{st["text"]}">{html.escape(code)}</text>')
        out.append(f'<text x="{x + col_w - 10}" y="{y + 22}" font-size="12" fill="{st["text"]}" text-anchor="end">'
                   f'{rc.role.title()}</text>')
        for n, line in enumerate(title):
            out.append(f'<text x="{x + 12}" y="{y + 43 + n * 16}" font-size="12.5" fill="{st["text"]}">{html.escape(line)}</text>')
        out.append("</g>")
    ly = height - 34
    lx = 30
    for role, st in ROLE_STYLE.items():
        dash = f' stroke-dasharray="{st["dash"]}"' if st["dash"] else ""
        out.append(f'<rect x="{lx}" y="{ly}" width="22" height="14" rx="3" fill="{st["fill"]}" stroke="{st["stroke"]}" stroke-width="2"{dash}/>')
        out.append(f'<text x="{lx + 30}" y="{ly + 11}" font-size="13" fill="{INK}">{role.title()}</text>')
        lx += 140
    out.append("</svg>")
    path.write_text("\n".join(out))
    return path


def render_dot(rm: Roadmap, path: Path) -> tuple[Path, list[Path]]:
    """Write a Graphviz DOT file; also render PNG/SVG if `dot` is on PATH."""
    lines = ["digraph roadmap {", '  rankdir=LR; nodesep=0.35; ranksep=0.9;',
             '  node [shape=box, style="rounded,filled", fontname="Helvetica", fontsize=11];',
             '  edge [color="#8a8a8a", arrowsize=0.7];',
             f'  label="{rm.career.name}: UC Berkeley roadmap (catalog {rm.catalog_year})"; labelloc=t; fontsize=18;']
    for i, s in enumerate(STAGES):
        members = [c for c in rm.order if rm.courses[c].stage == s]
        if not members:
            continue
        lines.append(f'  subgraph cluster_{i} {{ label="{s}"; style="rounded,dashed"; color="{BLUE}";')
        for c in members:
            st = ROLE_STYLE[rm.courses[c].role]
            style = "rounded,filled,dashed" if rm.courses[c].role == "elective" else "rounded,filled"
            label = f"{c}\\n{rm.courses[c].course.title[:34]}"
            lines.append(f'    "{c}" [label="{label}", fillcolor="{st["fill"]}", color="{st["stroke"]}", '
                         f'fontcolor="{st["text"]}", style="{style}", penwidth={st["width"]}];')
        lines.append("  }")
    for u, v, d in rm.graph.edges(data=True):
        lines.append(f'  "{u}" -> "{v}"' + (' [style=dashed, label="concurrent ok", fontsize=8]' if d.get("concurrent") else "") + ";")
    lines.append("}")
    path.write_text("\n".join(lines))
    rendered: list[Path] = []
    if shutil.which("dot"):
        for fmt in ("png", "svg"):
            target = path.with_name(path.stem + f"_graphviz.{fmt}")
            subprocess.run(["dot", f"-T{fmt}", str(path), "-o", str(target)], check=False, capture_output=True)
            if target.exists():
                rendered.append(target)
    return path, rendered
