"""Static roadmap images: a self-drawn layered SVG (no system dependencies) and a Graphviz
DOT file, rendered to PNG/SVG when the `dot` binary is installed."""

from __future__ import annotations

import html
import shutil
import subprocess
from pathlib import Path

from ..roadmap.generator import STAGES, Roadmap

ROLE_STYLE = {
    "core": {"fill": "#003262", "stroke": "#FDB515", "text": "#ffffff", "width": 3, "dash": ""},
    "recommended": {"fill": "#E6F0F7", "stroke": "#3B7EA1", "text": "#0b2540", "width": 2, "dash": ""},
    "prerequisite": {"fill": "#F3F4F6", "stroke": "#9CA3AF", "text": "#1f2937", "width": 1.5, "dash": ""},
    "elective": {"fill": "#ffffff", "stroke": "#7C3AED", "text": "#3b0764", "width": 2, "dash": "6 4"},
}
STAGE_COLORS = ["#10B981", "#3B7EA1", "#F59E0B", "#DC2626"]


def layered_positions(rm: Roadmap, col_w: int = 230, gap_x: int = 80, node_h: int = 58, gap_y: int = 22,
                      top: int = 120, left: int = 30) -> dict[str, tuple[int, int]]:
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
    col_w, node_h = 230, 58
    pos = layered_positions(rm, col_w=col_w, node_h=node_h)
    stages = [s for s in STAGES if any(rm.courses[c].stage == s for c in rm.order)]
    width = 30 + len(stages) * (col_w + 80)
    height = max(y for _, y in pos.values()) + node_h + 110
    out: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" '
        'font-family="Inter, Helvetica, Arial, sans-serif">',
        '<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">'
        '<path d="M0,0 L10,5 L0,10 z" fill="#6B7280"/></marker></defs>',
        f'<rect width="{width}" height="{height}" fill="#FAFAF7"/>',
        f'<text x="30" y="40" font-size="24" font-weight="700" fill="#003262">{html.escape(rm.career.name)} — UC Berkeley Roadmap</text>',
        f'<text x="30" y="64" font-size="13" fill="#4B5563">Catalog {rm.catalog_year} · arrows point from prerequisite to course · '
        'dashed arrow = may be taken concurrently · verify with the official catalog</text>',
    ]
    for i, s in enumerate(stages):
        x = 30 + i * (col_w + 80)
        color = STAGE_COLORS[STAGES.index(s)]
        out.append(f'<rect x="{x}" y="86" width="{col_w}" height="22" rx="11" fill="{color}" opacity="0.15"/>')
        out.append(f'<text x="{x + col_w / 2}" y="101" font-size="12" font-weight="700" fill="{color}" text-anchor="middle">'
                   f'{i + 1}. {html.escape(s.upper())}</text>')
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
        out.append(f'<path d="{path_d}" fill="none" stroke="#9CA3AF" stroke-width="1.4"{dash} marker-end="url(#arrow)"/>')
    for code in rm.order:
        rc = rm.courses[code]
        x, y = pos[code]
        st = ROLE_STYLE[rc.role]
        dash = f' stroke-dasharray="{st["dash"]}"' if st["dash"] else ""
        title = rc.course.title if len(rc.course.title) <= 32 else rc.course.title[:30] + "…"
        out.append(f'<g><title>{html.escape(code)}: {html.escape(rc.course.title)} — {html.escape(rc.why)}</title>')
        out.append(f'<rect x="{x}" y="{y}" width="{col_w}" height="{node_h}" rx="10" fill="{st["fill"]}" '
                   f'stroke="{st["stroke"]}" stroke-width="{st["width"]}"{dash}/>')
        out.append(f'<text x="{x + 12}" y="{y + 23}" font-size="14" font-weight="700" fill="{st["text"]}">{html.escape(code)}</text>')
        out.append(f'<text x="{x + col_w - 10}" y="{y + 22}" font-size="10" fill="{st["text"]}" text-anchor="end" opacity="0.8">'
                   f'{rc.role.upper()}</text>')
        out.append(f'<text x="{x + 12}" y="{y + 43}" font-size="11" fill="{st["text"]}" opacity="0.9">{html.escape(title)}</text></g>')
    ly = height - 34
    lx = 30
    for role, st in ROLE_STYLE.items():
        dash = f' stroke-dasharray="{st["dash"]}"' if st["dash"] else ""
        out.append(f'<rect x="{lx}" y="{ly}" width="22" height="14" rx="3" fill="{st["fill"]}" stroke="{st["stroke"]}" stroke-width="2"{dash}/>')
        out.append(f'<text x="{lx + 30}" y="{ly + 11}" font-size="12" fill="#374151">{role.title()}</text>')
        lx += 140
    out.append("</svg>")
    path.write_text("\n".join(out))
    return path


def render_dot(rm: Roadmap, path: Path) -> tuple[Path, list[Path]]:
    """Write a Graphviz DOT file; also render PNG/SVG if `dot` is on PATH."""
    lines = ["digraph roadmap {", '  rankdir=LR; nodesep=0.35; ranksep=0.9;',
             '  node [shape=box, style="rounded,filled", fontname="Helvetica", fontsize=11];',
             '  edge [color="#9CA3AF", arrowsize=0.7];',
             f'  label="{rm.career.name} — UC Berkeley roadmap (catalog {rm.catalog_year})"; labelloc=t; fontsize=18;']
    for i, s in enumerate(STAGES):
        members = [c for c in rm.order if rm.courses[c].stage == s]
        if not members:
            continue
        lines.append(f'  subgraph cluster_{i} {{ label="{s}"; style="rounded,dashed"; color="{STAGE_COLORS[i]}";')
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
