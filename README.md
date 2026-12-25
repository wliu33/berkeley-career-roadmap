# Berkeley Career Roadmaps

Pick a career and see which UC Berkeley majors and courses lead there, in the order you'd need to take them.

**[Try it here](https://wliu33.github.io/berkeley-career-roadmap/)**

![Data engineer roadmap](docs/sample-data-engineer.svg)

Course planning at Berkeley means jumping between the catalog, major requirements, and Reddit threads. This puts the
prerequisite chain for a career in one interactive map. Hover over a course to see everything it depends on and
everything it unlocks, or click it for details.

**Careers so far:** Data Engineer, Software Engineer, Data Scientist, Machine Learning Engineer, Product Manager,
Financial Analyst, Physician, Pharmacist, Nurse

## How it works

1. **Data:** 64 courses, 9 majors, and 9 careers live in YAML files. They're validated, then loaded into SQLite.
2. **Prerequisites:** a small parser reads rules like `DATA C8 and (COMPSCI 61A or DATA C88C) and MATH 54*`, where `*`
   means you can take it at the same time.
3. **Graph:** NetworkX turns those rules into a directed graph and checks it for cycles.
4. **Roadmap:** starting from a career's courses, it works backward to add missing prerequisites. When there's a
   choice, it picks the option that reuses courses already in the plan. Then it schedules everything into terms.
5. **Output:** an interactive web page, an SVG, and JSON.

## Run it

```bash
git clone https://github.com/wliu33/berkeley-career-roadmap.git
cd berkeley-career-roadmap
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
python main.py
```

Other commands:

```bash
python main.py careers                                  # list careers
python main.py generate "Data Engineer"                 # build one roadmap and open it
python main.py generate "ML engineer" -c "CS 61A"       # skip courses you've already taken
python main.py course "cs 61b"                          # look up one course
python main.py graph-check                              # look for cycles and missing courses
python main.py site                                     # rebuild the website in docs/
pytest                                                  # run the tests
```

Shorthand works, so `cs 61b` finds COMPSCI 61B and `math 1a` finds MATH 51, its new number.

## About the data

I curated the course data by hand, so it can be out of date. Every course is marked **unverified** until it's checked
against the [official catalog](https://undergraduate.catalog.berkeley.edu/), and the site shows that label. To check a
course, find its number in the catalog URL and run:

```bash
python main.py verify "COMPSCI 61B" --catalog-id 1044261 --apply
```

This isn't an official Berkeley tool. Confirm your plan with an advisor.

Student opinions are links to r/berkeley, Berkeleytime, and Rate My Professors. You can also show Reddit thread titles
by adding your own API keys to `.env` (see `.env.example`).

## What's next

- Check every course against the official catalog
- Show which courses are only offered in fall or spring
- Add more careers and majors, starting with cognitive science
