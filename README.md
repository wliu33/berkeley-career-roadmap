# Berkeley Career Roadmap Generator

Type in a career (e.g. "Data Engineer") and get an interactive UC Berkeley roadmap: which majors fit,
which courses to take, the order to take them in (based on the prerequisite graph), and links to
student discussions. Electives and alternative prerequisites are shown too.

![Sample roadmap](docs/sample-data-engineer.svg)

> **Accuracy first.** The bundled course data is a curated starting point, and every record is
> marked `unverified` until it's checked against the
> [official UC Berkeley catalog](https://undergraduate.catalog.berkeley.edu/). The app shows these
> flags everywhere. A roadmap doesn't guarantee graduation or satisfy degree requirements, so
> confirm your plan with an advisor.

## Features

| Feature | How it works | Concept |
|---|---|---|
| Career → major mapping | `data/careers.yaml`: each link has a written *why*; pre-professional paths (MD, PharmD, nursing) are labeled as such | Recommendation data modeling |
| Course database | YAML seed → validation → SQLite (`courses`, `prerequisite_edges`, `majors`, `careers`, `sources`, …) | ETL, relational modeling |
| AND/OR prerequisites | A recursive-descent parser for expressions like `DATA C8 and (COMPSCI 61A or DATA C88C) and (MATH 54* or EECS 16A*)`; `*` = may be taken concurrently | Parsing, boolean logic |
| Dependency graph | NetworkX DAG with cycle detection, roots, topological order, and longest prerequisite chains | Graph theory |
| Roadmap generation | Prerequisite closure, OR resolution (reuses planned courses), stage levels, and a term schedule built by greedy list scheduling | Algorithms |
| Visualizations | A self-contained interactive HTML page (hover to trace chains, click for details), a static SVG, and Graphviz DOT | Data visualization |
| Student experiences | Reddit search links by default; optional official Reddit API with caching and theme counts; Rate My Professors and Berkeleytime links | API integration |
| Official catalog check | `verify` reads the course's record from the official catalog and compares it with the database | Web data collection |

## Quick start (VS Code)

```bash
git clone <your-repo-url> berkeley-career-roadmap
cd berkeley-career-roadmap
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
python main.py
```

In VS Code: **File → Open Folder…** and pick this folder. Accept the recommended Python extension,
then open the **Run and Debug** panel and choose one of these:

- **Roadmap: interactive** — the guided terminal experience
- **Roadmap: Data Engineer (non-interactive)**
- **Tests**

`.vscode/settings.json` points VS Code at the `.venv` interpreter, and the Testing panel finds the pytest suite on its own.

## Commands

```bash
python main.py                                   # interactive: choose a career, explore courses
python main.py careers                           # list supported careers
python main.py generate "Data Engineer"          # build the roadmap and open the HTML
python main.py generate "ML engineer" -c "CS 61A" -c "Math 1A"   # skip courses you've completed
python main.py generate "Data Scientist" --prefer "EECS 16A"      # choose a different OR alternative
python main.py generate swe --no-electives --per-term 2 --no-open
python main.py generate "Data Engineer" --json   # machine-readable output
python main.py course "cs 61b"                   # details, prerequisite chain, review links
python main.py graph-check                       # cycles, roots, missing references, topological order
python main.py ingest                            # re-validate the YAML and rebuild SQLite
python main.py verify "COMPSCI 61B" --catalog-id <id> [--apply]   # compare with the official catalog
```

Results are written to `output/`: `<career>.html` (interactive), `.svg`, `.json`, and `.dot`.
If Graphviz is installed (`brew install graphviz`), the `.dot` file is also rendered to PNG and SVG.

Student shorthand works for course codes: `cs 61b` → `COMPSCI 61B`, `data 100` → `DATA C100`.

## Supported careers

Data Engineer, Software Engineer, Data Scientist, Machine Learning Engineer, Product Manager,
Financial Analyst, Physician, Pharmacist, Nurse. Unknown careers are **not guessed**. The app
suggests close matches or asks you to add the career to the data.

## Architecture

```
main.py                          entry point
berkeley_roadmap/
  cli.py                         Typer + Rich terminal UI
  pipeline.py                    ETL orchestration (auto-rebuilds DB when YAML changes)
  models.py                      Course, Major, Career, Catalog dataclasses
  data_collection/
    seed_loader.py               load + validate YAML (duplicates, bad expressions, unknown refs)
    catalog_client.py            official-catalog fetcher (Nuxt "devalue" payload decoder, rate-limited)
    overrides.py                 merge verified catalog values (data/catalog_overrides.yaml)
  database/                      schema.sql + SQLite repository (keyed by catalog year)
  career_mapping/matcher.py      conservative fuzzy matching of free-text careers
  prerequisites/
    expression.py                AND/OR/concurrent expression parser + evaluator + chooser
    graph.py                     NetworkX graph, cycles, topo order, chains
  roadmap/
    generator.py                 closure, OR resolution, levels/stages, term scheduling, major coverage
    export.py                    roadmap → JSON
  reviews/                       Reddit API (optional), link builders, aggregator with cache
  visualization/                 interactive HTML template, static SVG, DOT
data/                            courses/*.yaml, majors.yaml, careers.yaml, instructors.yaml
tests/                           pytest suite (parser, graph, roadmap, matching, DB, catalog decoding)
```

## Data and verification

- Each course has its units, description (a short original summary), prerequisite expression, notes,
  cross-listings, catalog year, and a `verification` flag. Sources and retrieval dates go into the
  `sources` table.
- **To verify a course:** search for it on
  [undergraduate.catalog.berkeley.edu](https://undergraduate.catalog.berkeley.edu/courses), copy the
  number from the course page URL (`/courses/<id>`), then run:

  ```bash
  python main.py verify "COMPSCI 61B" --catalog-id <id>
  ```

  This shows our data next to the official title, units, and requisite text. Add `--apply` to record
  the official values, source URL, and retrieval date in `data/catalog_overrides.yaml` and mark the
  course `verified`. If the prerequisite expression in `data/courses/*.yaml` differs from the
  official text, update it by hand.
- **Catalog years:** courses are keyed by `(code, catalog_year)`, and `--catalog-year` picks which
  year to use.

### Adding a career

Add an entry to `data/careers.yaml` with majors (`fit` plus a `why`) and courses (`role`:
`core` / `recommended` / `elective`, plus a `why`). Quote any value that contains a comma. Then run
`python main.py ingest`. The validator rejects unknown majors or courses, duplicate entries, and
invalid roles.

## Student reviews: what's fetched and what's linked

- **Reddit:** with no credentials, the app shows an r/berkeley search link for each course. To fetch
  discussions, create a free "script" app at <https://www.reddit.com/prefs/apps>, copy
  `.env.example` to `.env`, fill in `REDDIT_CLIENT_ID` and `REDDIT_CLIENT_SECRET`, and run with
  `--fetch-reviews`. The app stores only titles, links, dates, and scores, caches them for 7 days,
  and computes theme counts (workload, exams, projects, …) locally.
- **Rate My Professors:** there's no public API, and its terms prohibit scraping, so the app links
  to RMP searches. Instructors change every term. You can add instructors you've confirmed on the
  [class schedule](https://classes.berkeley.edu/) to `data/instructors.yaml` to get per-professor RMP links.
- Ratings and reviews are never fabricated. Opinions are labeled as subjective, with their source and date.

## Tests

```bash
pytest -q
```

## Milestone status

1. ✅ CLI and career selection
2. ✅ Structured course/major database (seed + SQLite + official-catalog verifier). **Next:** verify all seed records against the catalog.
3. ✅ Prerequisite graph with AND/OR/concurrent logic, cycle detection, and topological ordering
4. ✅ Career roadmaps with stages, terms, alternatives, and major coverage
5. ✅ Interactive HTML, SVG, and DOT visualizations
6. ✅ Review integration: links, plus the optional Reddit API
7. ✅ Tests, documentation, and error handling

Ideas for later: a bulk catalog-id lookup, offering-term data (Fall/Spring), a web front end, and more careers.
