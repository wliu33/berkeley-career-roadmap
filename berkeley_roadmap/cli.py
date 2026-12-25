"""Terminal interface (Typer + Rich)."""

from __future__ import annotations

import json
import re
import webbrowser
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.prompt import Confirm, Prompt
from rich.table import Table
from rich.tree import Tree

from .career_mapping.matcher import match_career, resolve_career
from .config import OUTPUT_DIR, PROJECT_ROOT, load_dotenv
from .models import Career, Catalog
from .pipeline import get_catalog, ingest
from .prerequisites.expression import parse
from .prerequisites.graph import analyze, build_graph, prerequisite_chain, topological_order
from .reviews.aggregator import get_reviews, load_instructors
from .reviews.links import reddit_search_url
from .roadmap.export import roadmap_to_dict
from .roadmap.generator import Roadmap, generate_roadmap
from .visualization.interactive import render_html
from .visualization.site import build_site
from .visualization.static_graph import render_dot, render_svg

app = typer.Typer(add_completion=False, help="Generate UC Berkeley course roadmaps for a career.", no_args_is_help=False)
console = Console()

ROLE_COLORS = {"core": "bold yellow", "recommended": "cyan", "prerequisite": "white", "elective": "magenta"}


def _load(catalog_year: Optional[str]) -> Catalog:
    try:
        return get_catalog(catalog_year)
    except (LookupError, ValueError) as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(1)


def _careers_table(catalog: Catalog) -> Table:
    t = Table(title="Careers with roadmaps", header_style="bold", show_lines=False)
    t.add_column("#", justify="right", style="dim")
    t.add_column("Career", style="bold")
    t.add_column("Pathway")
    t.add_column("Relevant majors")
    for i, c in enumerate(catalog.careers.values(), 1):
        majors = ", ".join(catalog.majors[m.major_id].name for m in c.majors if m.major_id in catalog.majors)
        t.add_row(str(i), c.name, c.pathway, majors)
    return t


def _pick_career(query: str, catalog: Catalog) -> Career | None:
    careers = list(catalog.careers.values())
    if query.strip().isdigit() and 1 <= int(query) <= len(careers):
        return careers[int(query) - 1]
    career = resolve_career(query, catalog)
    if career:
        return career
    suggestions = match_career(query, catalog)
    if suggestions:
        console.print(f"[yellow]I'm not sure which career you mean by “{query}”. Closest matches:[/yellow]")
        for i, m in enumerate(suggestions, 1):
            console.print(f"  {i}. {m.career.name}")
    else:
        console.print(f"[yellow]“{query}” isn't in the career database yet.[/yellow] "
                      "Rather than guess, add it to data/careers.yaml (see README) or pick a listed career.")
    return None


def _print_roadmap(rm: Roadmap) -> None:
    c = rm.career
    console.print(Panel.fit(f"[bold]{c.name}[/bold]\n{c.summary}", title="UC Berkeley Career Roadmap",
                            subtitle=f"catalog {rm.catalog_year}", border_style="blue"))
    if c.professional_school:
        ps = c.professional_school
        console.print(Panel(f"[bold]{ps.get('degree')}[/bold]\n{ps.get('note', '')}",
                            title="Professional school required", border_style="yellow"))

    mt = Table(title="Relevant majors", header_style="bold")
    mt.add_column("Major", style="bold")
    mt.add_column("Fit")
    mt.add_column("Why")
    mt.add_column("Requirements covered", justify="right")
    for m in rm.majors:
        total = len(m.covered) + len(m.missing)
        mt.add_row(m.major.name, m.fit, m.why, f"{len(m.covered)}/{total}")
    console.print(mt)

    tree = Tree("[bold]Roadmap by stage[/bold]  [dim](arrows: take prerequisites first)[/dim]")
    for stage, items in rm.by_stage().items():
        branch = tree.add(f"[bold blue]{stage}[/bold blue]")
        for rc in items:
            pre = ", ".join(rc.chosen_prereqs + [f"{p} (concurrent ok)" for p in rc.concurrent_prereqs]) or "none"
            flag = "" if rc.course.is_verified else " [dim]· unverified[/dim]"
            branch.add(f"[{ROLE_COLORS[rc.role]}]{rc.course.code}[/] {rc.course.title} "
                       f"[dim]({rc.role}; needs: {pre})[/dim]{flag}\n   [italic]{rc.why}[/italic]")
    console.print(tree)

    tt = Table(title="Suggested sequence (roadmap courses only, add breadth/major electives alongside)", header_style="bold")
    tt.add_column("Term", justify="right")
    tt.add_column("Courses")
    tt.add_column("Units", justify="right")
    for i, term in enumerate(rm.terms, 1):
        units = sum(rm.courses[x].course.units or 0 for x in term)
        tt.add_row(str(i), ", ".join(f"[{ROLE_COLORS[rm.courses[x].role]}]{x}[/]" for x in term), f"{units:g}")
    console.print(tt)

    if rm.alternatives:
        at = Table(title="Alternative prerequisite paths", header_style="bold")
        at.add_column("Needed for")
        at.add_column("Options")
        at.add_column("Chosen")
        for a in rm.alternatives:
            at.add_row(", ".join(a.courses), " | ".join(a.options), a.chosen)
        console.print(at)
    for w in rm.warnings:
        console.print(f"[yellow]⚠ {w}[/yellow]")


def _write_outputs(rm: Roadmap, fetch_reviews: bool, out_dir: Path) -> dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    instructors = load_instructors()
    reviews = {}
    with Progress(SpinnerColumn(), TextColumn("{task.description}"), console=console, transient=True) as prog:
        task = prog.add_task("Gathering review links…", total=None)
        for code in rm.order:
            if fetch_reviews:
                prog.update(task, description=f"Searching r/berkeley for {code}…")
            reviews[code] = get_reviews(code, fetch=fetch_reviews, instructors=instructors)
        prog.update(task, description="Rendering visualizations…")
        data = roadmap_to_dict(rm, reviews)
        stem = rm.career.id
        paths = {
            "html": render_html(data, out_dir / f"{stem}.html"),
            "svg": render_svg(rm, out_dir / f"{stem}.svg"),
            "json": out_dir / f"{stem}.json",
        }
        paths["json"].write_text(json.dumps(data, indent=2))
        dot_path, rendered = render_dot(rm, out_dir / f"{stem}.dot")
        paths["dot"] = dot_path
        for r in rendered:
            paths[r.suffix.lstrip(".") + "_graphviz"] = r
    notes = {r.note for r in reviews.values() if r.note}
    for n in notes:
        console.print(f"[dim]{n}[/dim]")
    return paths


_NICK_TO_DEPT = {"CS": "COMPSCI", "MCB": "MCELLBI", "IB": "INTEGBI", "BIO": "BIOLOGY", "PH": "PUBHLTH", "NST": "NUSCTX"}


# Courses Berkeley renumbered; students still search for the old names.
_RENAMED = {"MATH 1A": "MATH 51", "MATH 1B": "MATH 52"}


def resolve_course_code(text: str, catalog: Catalog) -> str:
    """Accept student shorthand: 'cs 61b' -> COMPSCI 61B, 'data 100' -> DATA C100."""
    code = " ".join(text.upper().split())
    m = re.match(r"^([A-Z&]+)\s*([A-Z]{0,2}\d+[A-Z]{0,3})$", code)
    if not m:
        return code
    dept, num = _NICK_TO_DEPT.get(m.group(1), m.group(1)), m.group(2)
    renamed = _RENAMED.get(f"{dept} {num}")
    if renamed in catalog.courses:
        return renamed
    for candidate in (f"{dept} {num}", f"{dept} C{num}"):
        if candidate in catalog.courses:
            return candidate
    return f"{dept} {num}"


def _course_detail(code: str, catalog: Catalog, fetch_reviews: bool = False) -> None:
    code = resolve_course_code(code, catalog)
    course = catalog.courses.get(code)
    if not course:
        close = [c for c in catalog.courses if code.replace(" ", "") in c.replace(" ", "")]
        console.print(f"[red]{code} is not in the database.[/red]" + (f" Did you mean: {', '.join(close[:5])}?" if close else ""))
        return
    node = parse(course.prerequisites)
    g = build_graph(catalog.courses)
    chain = prerequisite_chain(catalog.courses, code)
    rev = get_reviews(code, fetch=fetch_reviews)
    body = [
        f"[bold]{course.title}[/bold]  ·  {course.units} units  ·  {course.department}",
        "",
        course.description,
        "",
        f"[bold]Prerequisites:[/bold] {node.to_text() if node else 'None'}",
    ]
    if course.prerequisites_note:
        body.append(f"[dim]{course.prerequisites_note}[/dim]")
    body += [
        f"[bold]Longest prerequisite chain:[/bold] {' → '.join(chain)}",
        f"[bold]Unlocks:[/bold] {', '.join(sorted(g.successors(code))) or 'nothing else in the database'}",
        f"[bold]Verification:[/bold] {course.verification}",
        f"[bold]Official catalog:[/bold] {course.catalog_url}",
        "",
        "[bold]Student experiences[/bold]",
    ]
    if rev.discussions and rev.discussions.get("posts"):
        for p in rev.discussions["posts"][:5]:
            body.append(f"  • {p['title']} ({p['created']}, {p['score']} pts) {p['url']}")
        if rev.discussions.get("themes"):
            body.append("  Themes: " + ", ".join(f"{k} ({v})" for k, v in rev.discussions["themes"].items()))
        body.append(f"  [dim]Source: {rev.discussions['source']}, fetched {rev.discussions.get('fetched_at')}[/dim]")
    body.append(f"  Reddit: {reddit_search_url(code)}")
    body.append(f"  Who teaches it: {rev.class_schedule_url}")
    body.append(f"  Professor ratings: {rev.rmp_school_url}")
    if rev.note:
        body.append(f"  [dim]{rev.note}[/dim]")
    console.print(Panel("\n".join(body), title=code, border_style="cyan"))


def _run_generate(career: Career, catalog: Catalog, prefer, completed, no_electives, per_term, fetch_reviews,
                  open_browser: bool, out_dir: Path, as_json: bool = False) -> Roadmap:
    with Progress(SpinnerColumn(), TextColumn("{task.description}"), console=console, transient=True) as prog:
        prog.add_task("Building prerequisite graph and roadmap…", total=None)
        rm = generate_roadmap(career, catalog, prefer=set(prefer), include_electives=not no_electives,
                              per_term=per_term, completed=set(completed))
    if not as_json:
        _print_roadmap(rm)
    paths = _write_outputs(rm, fetch_reviews, out_dir)
    if as_json:
        console.print_json(paths["json"].read_text())
        return rm
    ft = Table(title="Generated files", show_header=False, box=None)
    for k, p in paths.items():
        ft.add_row(f"[bold]{k}[/bold]", str(p))
    console.print(ft)
    if open_browser:
        webbrowser.open(paths["html"].resolve().as_uri())
    return rm


def _norm_codes(values: list[str], catalog: Catalog | None = None) -> list[str]:
    if catalog is None:
        return [" ".join(v.upper().split()) for v in values if v.strip()]
    return [resolve_course_code(v, catalog) for v in values if v.strip()]


@app.callback(invoke_without_command=True)
def main(ctx: typer.Context,
         catalog_year: Optional[str] = typer.Option(None, help="Catalog year, e.g. 2025-26 (default: latest)")):
    """Run with no command for the interactive experience."""
    load_dotenv()
    if ctx.invoked_subcommand is None:
        interactive(catalog_year)


def interactive(catalog_year: Optional[str] = None) -> None:
    console.print(Panel.fit(
        "[bold blue]Berkeley Career Roadmap Generator[/bold blue]\n"
        "Find the UC Berkeley majors and courses that lead toward a career, in prerequisite order.\n"
        "[dim]Data is a curated starting point. Always confirm with the official catalog and an advisor.[/dim]",
        border_style="yellow"))
    catalog = _load(catalog_year)
    console.print(_careers_table(catalog))
    career = None
    while career is None:
        query = Prompt.ask("\n[bold]What career are you interested in pursuing?[/bold] (name or number, 'q' to quit)")
        if query.strip().lower() in {"q", "quit", "exit"}:
            raise typer.Exit()
        career = _pick_career(query, catalog)
    completed_raw = Prompt.ask("Courses you've already completed (comma-separated, Enter to skip)", default="", show_default=False)
    completed = _norm_codes(completed_raw.split(","), catalog)
    _run_generate(career, catalog, [], completed, False, 3, False, False, OUTPUT_DIR)
    if Confirm.ask("Open the interactive roadmap in your browser?", default=True):
        webbrowser.open((OUTPUT_DIR / f"{career.id}.html").resolve().as_uri())
    while True:
        code = Prompt.ask("\nExplore a course in detail? Enter a code (e.g. COMPSCI 61B) or press Enter to finish",
                          default="", show_default=False)
        if not code.strip():
            break
        _course_detail(code, catalog)
    console.print("[bold green]Good luck and go Bears![/bold green]")


@app.command()
def generate(
    career: str = typer.Argument(..., help="Career name, alias, or number from `careers`"),
    prefer: list[str] = typer.Option([], "--prefer", "-p", help="Prefer this course when a prerequisite has alternatives (repeatable)"),
    completed: list[str] = typer.Option([], "--completed", "-c", help="Course you've already completed (repeatable)"),
    no_electives: bool = typer.Option(False, "--no-electives", help="Leave out elective suggestions"),
    per_term: int = typer.Option(3, min=1, max=6, help="Max roadmap courses per term"),
    fetch_reviews: bool = typer.Option(False, "--fetch-reviews", help="Query the Reddit API (needs credentials in .env)"),
    open_browser: bool = typer.Option(True, "--open/--no-open", help="Open the HTML roadmap when done"),
    as_json: bool = typer.Option(False, "--json", help="Print the roadmap as JSON"),
    catalog_year: Optional[str] = typer.Option(None, help="Catalog year (default: latest)"),
    out_dir: Path = typer.Option(OUTPUT_DIR, help="Where to write HTML/SVG/JSON files"),
):
    """Generate a roadmap for CAREER without prompts."""
    catalog = _load(catalog_year)
    picked = _pick_career(career, catalog)
    if not picked:
        raise typer.Exit(1)
    _run_generate(picked, catalog, _norm_codes(prefer, catalog), _norm_codes(completed, catalog), no_electives, per_term,
                  fetch_reviews, open_browser and not as_json, out_dir, as_json)


@app.command("careers")
def list_careers(catalog_year: Optional[str] = typer.Option(None)):
    """List supported careers."""
    console.print(_careers_table(_load(catalog_year)))


@app.command()
def course(code: str = typer.Argument(..., help='Course code, e.g. "COMPSCI 61B"'),
           fetch_reviews: bool = typer.Option(False, "--fetch-reviews"),
           catalog_year: Optional[str] = typer.Option(None)):
    """Show details, prerequisite chain, and review links for one course."""
    _course_detail(code, _load(catalog_year), fetch_reviews)


@app.command("site")
def site_cmd(out_dir: Path = typer.Option(PROJECT_ROOT / "docs", help="Folder to write the website to"),
             catalog_year: Optional[str] = typer.Option(None, help="Catalog year (default: latest)")):
    """Build the static website: a home page plus one interactive roadmap per career."""
    pages = build_site(_load(catalog_year), out_dir)
    console.print(f"[green]Wrote {len(pages)} pages to {out_dir}[/green]")


@app.command("ingest")
def ingest_cmd():
    """Validate the seed YAML and (re)build the SQLite database."""
    report, counts = ingest()
    for w in report.warnings:
        console.print(f"[yellow]warning:[/yellow] {w}")
    for e in report.errors:
        console.print(f"[red]error:[/red] {e}")
    if not report.ok:
        raise typer.Exit(1)
    console.print("[green]Database rebuilt:[/green] " + ", ".join(f"{k}={v}" for k, v in counts.items()))


@app.command("graph-check")
def graph_check(catalog_year: Optional[str] = typer.Option(None)):
    """Validate the prerequisite graph: cycles, roots, missing courses, longest chain."""
    catalog = _load(catalog_year)
    rep = analyze(catalog.courses)
    console.print(f"[bold]Courses:[/bold] {len(catalog.courses)}")
    console.print(f"[bold]Cycles:[/bold] {'none' if not rep.cycles else rep.cycles}")
    console.print(f"[bold]No prerequisites ({len(rep.roots)}):[/bold] {', '.join(rep.roots)}")
    console.print(f"[bold]Referenced but not in database:[/bold] {', '.join(rep.external) or 'none'}")
    console.print(f"[bold]Longest chain:[/bold] {' → '.join(rep.longest_chain)}")
    console.print(f"[bold]Topological order:[/bold] {', '.join(topological_order(build_graph(catalog.courses)))}")
    if rep.cycles:
        raise typer.Exit(1)


@app.command()
def verify(code: str = typer.Argument(..., help='Course code, e.g. "COMPSCI 61B"'),
           catalog_id: str = typer.Option(..., "--catalog-id", help="Number from the course URL on undergraduate.catalog.berkeley.edu"),
           apply: bool = typer.Option(False, "--apply", help="Save official values to data/catalog_overrides.yaml")):
    """Compare a course against the official Berkeley catalog."""
    from .data_collection.catalog_client import fetch_course
    from .data_collection.overrides import save_override

    code = " ".join(code.upper().split())
    catalog = _load(None)
    ours = catalog.courses.get(code)
    with console.status("Fetching official catalog record…"):
        try:
            official = fetch_course(catalog_id)
        except Exception as exc:
            console.print(f"[red]Could not fetch catalog record: {exc}[/red]")
            raise typer.Exit(1)
    if official.display_code.replace(" ", "") != code.replace(" ", ""):
        console.print(f"[red]Catalog id {catalog_id} is {official.display_code}, not {code}.[/red]")
        raise typer.Exit(1)
    t = Table(title=f"{code}: database vs official catalog", header_style="bold")
    t.add_column("Field")
    t.add_column("This database")
    t.add_column("Official catalog")
    t.add_row("Title", ours.title if ours else "-", official.title)
    t.add_row("Units", str(ours.units) if ours else "-", official.units_text)
    t.add_row("Prerequisites", (parse(ours.prerequisites).to_text() if ours and ours.prerequisites else "None"),
              "\n".join(f"{r['type']}: {r['text']}" for r in official.requisites) or "None listed")
    console.print(t)
    console.print(f"[dim]Source: {official.url} (retrieved {official.retrieved_at})[/dim]")
    if apply:
        save_override(code, official)
        console.print("[green]Saved to data/catalog_overrides.yaml.[/green] Review the prerequisite expression in "
                      "data/courses/*.yaml against the official text above, then run `python main.py ingest`.")


if __name__ == "__main__":
    app()
