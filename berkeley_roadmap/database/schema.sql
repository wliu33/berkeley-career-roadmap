-- Berkeley Career Roadmap schema. Courses are keyed by (code, catalog_year) so multiple
-- catalog years can coexist.
CREATE TABLE IF NOT EXISTS courses (
    code               TEXT NOT NULL,
    catalog_year       TEXT NOT NULL,
    title              TEXT NOT NULL,
    units              REAL,
    department         TEXT,
    description        TEXT,
    level              TEXT,
    prerequisites      TEXT,          -- AND/OR expression (see data/README.md)
    prerequisites_note TEXT,
    cross_listed       TEXT,          -- JSON array
    verification       TEXT NOT NULL DEFAULT 'unverified',
    catalog_id         TEXT,
    PRIMARY KEY (code, catalog_year)
);

CREATE TABLE IF NOT EXISTS prerequisite_edges (
    course_code   TEXT NOT NULL,
    prereq_code   TEXT NOT NULL,
    catalog_year  TEXT NOT NULL,
    concurrent    INTEGER NOT NULL DEFAULT 0,
    alternative   INTEGER NOT NULL DEFAULT 0,  -- edge is one option of an OR group
    PRIMARY KEY (course_code, prereq_code, catalog_year)
);

CREATE TABLE IF NOT EXISTS sources (
    entity_type   TEXT NOT NULL,   -- course | major | career
    entity_id     TEXT NOT NULL,
    catalog_year  TEXT,
    url           TEXT NOT NULL,
    retrieved_at  TEXT,
    PRIMARY KEY (entity_type, entity_id, url)
);

CREATE TABLE IF NOT EXISTS majors (
    id           TEXT PRIMARY KEY,
    name         TEXT NOT NULL,
    college      TEXT,
    notes        TEXT,
    verification TEXT NOT NULL DEFAULT 'unverified'
);

CREATE TABLE IF NOT EXISTS major_requirements (
    major_id     TEXT NOT NULL REFERENCES majors(id),
    position     INTEGER NOT NULL,
    label        TEXT NOT NULL,
    option_index INTEGER NOT NULL,
    course_code  TEXT NOT NULL,
    PRIMARY KEY (major_id, position, option_index, course_code)
);

CREATE TABLE IF NOT EXISTS careers (
    id                  TEXT PRIMARY KEY,
    name                TEXT NOT NULL,
    aliases             TEXT,     -- JSON array
    pathway             TEXT,
    summary             TEXT,
    professional_school TEXT      -- JSON object or NULL
);

CREATE TABLE IF NOT EXISTS career_majors (
    career_id TEXT NOT NULL REFERENCES careers(id),
    major_id  TEXT NOT NULL REFERENCES majors(id),
    position  INTEGER NOT NULL,
    fit       TEXT NOT NULL,
    why       TEXT,
    PRIMARY KEY (career_id, major_id)
);

CREATE TABLE IF NOT EXISTS career_courses (
    career_id   TEXT NOT NULL REFERENCES careers(id),
    course_code TEXT NOT NULL,
    position    INTEGER NOT NULL,
    role        TEXT NOT NULL,
    why         TEXT,
    PRIMARY KEY (career_id, course_code)
);

CREATE TABLE IF NOT EXISTS review_cache (
    course_code TEXT NOT NULL,
    source      TEXT NOT NULL,   -- reddit
    fetched_at  TEXT NOT NULL,
    payload     TEXT NOT NULL,   -- JSON
    PRIMARY KEY (course_code, source)
);

CREATE TABLE IF NOT EXISTS metadata (
    key   TEXT PRIMARY KEY,
    value TEXT
);
