# Berkeley Career Roadmaps

Pick a career and see which Berkeley courses you'd need for it, in the order you'd take them.

**[Try it here!](https://wliu33.github.io/berkeley-career-roadmap/)**

![Data engineer roadmap](docs/sample-data-engineer.svg)

If you go to Berkeley, you know that planning your classes means having a million tabs open: the catalog, your major requirements, and a bunch of Reddit threads. I wanted to see everything in one place, so this turns it into a map. If you hover over a course, you'll see what you need to take before it and what it unlocks. You can also click on it for more details.

Right now there are 9 careers: data engineer, software engineer, data scientist, machine learning engineer, product manager, financial analyst, physician, pharmacist, and nurse.

## How it works

The data for 64 courses, 9 majors, and 9 careers is in YAML files, which get checked and loaded into SQLite. Then I wrote a small parser to read prerequisites like `DATA C8 and (COMPSCI 61A or DATA C88C) and MATH 54*` (the `*` means you can take it at the same time).

NetworkX turns all of that into a graph. When you pick a career, it starts from the courses you need and works backwards to fill in any prerequisites that are missing. If there's more than one option, it goes with courses that are already in your plan. After that, it splits everything up by term.

## How to run it

```bash
git clone https://github.com/wliu33/berkeley-career-roadmap.git
cd berkeley-career-roadmap
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
python main.py
```

Here are some other things you can do:

```bash
python main.py careers                              # see all the careers
python main.py generate "Data Engineer"             # make one roadmap and open it
python main.py generate "ML engineer" -c "CS 61A"   # leave out classes you already took
python main.py course "cs 61b"                      # look up a course
python main.py graph-check                          # check for loops and missing courses
python main.py site                                 # rebuild the website
pytest                                              # run the tests
```

You don't have to type the full course name. `cs 61b` works for COMPSCI 61B, and `math 1a` will find MATH 51 since that's the new number.

## Before you use this to plan your classes

This isn't an official Berkeley tool, so please double check with an advisor!

Some of the course info might be out of date. Courses are marked **unverified** until they've been checked against the [official catalog](https://undergraduate.catalog.berkeley.edu/). If you want to check one, get its number from the catalog URL and run this:

```bash
python main.py verify "COMPSCI 61B" --catalog-id 1044261 --apply
```

For student opinions, there are links to r/berkeley, Berkeleytime, and Rate My Professors. If you want Reddit thread titles to show up too, add your own API keys to `.env` (there's an example in `.env.example`).

## What I want to add next

- Check all of the courses against the catalog
- Show which classes are only offered in the fall or spring
- More careers and majors, starting with cognitive science since that's one of mine
