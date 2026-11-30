# Seed data

Hand-curated YAML that the ETL step (`python main.py ingest`) validates and loads into SQLite.

**Verification status matters.** Every record carries `verification`:

- `unverified` — curated from general knowledge of the Berkeley catalog; prerequisites and units
  may be out of date. Treat as a starting point and confirm in the official catalog.
- `verified` — checked against the official UC Berkeley catalog page listed in `sources`
  (set automatically by `python main.py verify <CODE> --catalog-id <ID>`).

Descriptions are short original summaries, not copies of catalog text.

## Prerequisite expression syntax

```
COMPSCI 61B and (COMPSCI 70 or MATH 55)
DATA C8 and (COMPSCI 61A or DATA C88C) and (MATH 54* or EECS 16A*)
```

- `and` / `or` with parentheses (`and` binds tighter than `or`).
- A trailing `*` means the course may be taken concurrently.
- Anything the expression cannot capture (e.g. "or equivalent experience", "consent of instructor")
  goes in `prerequisites_note`.
