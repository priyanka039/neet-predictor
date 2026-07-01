-- NEET predictor Phase 1 schema.
-- All sources are normalized into these tables. Raw per-candidate allotment rows
-- are the ground truth; cutoffs are derived from them by aggregation.

PRAGMA foreign_keys = ON;

-- Canonical college record. One row per real-world institution.
CREATE TABLE IF NOT EXISTS colleges (
    college_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    college_name    TEXT NOT NULL,            -- a human-readable canonical name
    normalized_name TEXT NOT NULL UNIQUE,     -- aggressively normalized key
    state           TEXT,
    college_type    TEXT                       -- e.g. government / deemed / central / aiims
);

-- Every raw name variant seen for a college, mapped to its canonical college_id.
-- MCC naming is inconsistent year to year, so we resolve identity via aliases
-- rather than relying on string normalization alone.
CREATE TABLE IF NOT EXISTS college_aliases (
    alias_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    college_id      INTEGER NOT NULL REFERENCES colleges(college_id),
    raw_name        TEXT NOT NULL UNIQUE,     -- exactly as scraped (one row per spelling)
    normalized_name TEXT NOT NULL,            -- normalized key (NOT unique: many spellings -> one key)
    first_seen_year INTEGER,
    source          TEXT                       -- e.g. 'MCC'
);
CREATE INDEX IF NOT EXISTS idx_alias_norm ON college_aliases (normalized_name);

-- Raw per-candidate allotment rows (the traceable ground truth).
-- candidate_category is stored as an attribute but is NEVER used for cutoff grouping.
CREATE TABLE IF NOT EXISTS allotments (
    allotment_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    rank                INTEGER NOT NULL,      -- NEET UG All India Rank (AIR)
    quota_type          TEXT NOT NULL,         -- AIQ / state / deemed / management / NRI
    college_id          INTEGER NOT NULL REFERENCES colleges(college_id),
    course              TEXT NOT NULL,         -- MBBS / BDS / etc
    allotted_category   TEXT NOT NULL,         -- category of the SEAT awarded
    candidate_category  TEXT,                  -- candidate's home category (attribute only)
    year                INTEGER NOT NULL,
    round               TEXT NOT NULL,         -- 'R1', 'R2', 'MOPUP', 'STRAY', ...
    counselling_body    TEXT NOT NULL,         -- 'MCC', 'MH-CET', ...
    source_url          TEXT,
    scrape_date         TEXT
);

-- Derived cutoffs. Matches the Phase 1 output schema. normalized_percentile is
-- populated in Phase 2 (left NULL here, but the column exists so no migration later).
CREATE TABLE IF NOT EXISTS cutoffs (
    cutoff_id             INTEGER PRIMARY KEY AUTOINCREMENT,
    college_id            INTEGER NOT NULL REFERENCES colleges(college_id),
    college_name          TEXT NOT NULL,
    course                TEXT NOT NULL,
    state                 TEXT,
    counselling_body      TEXT NOT NULL,
    quota_type            TEXT NOT NULL,
    category              TEXT NOT NULL,       -- == allotted_category
    year                  INTEGER NOT NULL,
    round                 TEXT NOT NULL,
    opening_rank          INTEGER,             -- min(rank) in the cell
    closing_rank          INTEGER,             -- max(rank) in the cell
    total_seats_category  INTEGER,             -- count(*) of allotments in the cell
    normalized_percentile REAL,                -- Phase 2: AIR vs total_appeared (cross-year)
    -- APPROXIMATE PROXY — not a true category-internal percentile. Computed as AIR
    -- against the NTA category *qualified* pool; NULL when AIR exceeds that pool.
    -- AIR is all-India, never category-scoped, so this is only loosely meaningful
    -- when AIR << pool size. Do NOT use for precise Phase 3 modeling; prefer
    -- normalized_percentile. True category-internal rank may be derived later from
    -- allotments if needed.
    category_percentile   REAL,
    scraped_source_url    TEXT,
    scrape_date           TEXT,
    UNIQUE (college_id, course, quota_type, category, year, round)
);

-- One row per scrape run, for auditability.
CREATE TABLE IF NOT EXISTS scrape_log (
    log_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    source_url    TEXT,
    scrape_date   TEXT,
    file_path     TEXT,
    status        TEXT,                         -- 'ok' / 'flagged' / 'error'
    rows_parsed   INTEGER,
    rows_flagged  INTEGER,
    notes         TEXT
);

-- Phase 2: per-year paper-difficulty metadata + high-uncertainty flag.
CREATE TABLE IF NOT EXISTS year_meta (
    year              INTEGER PRIMARY KEY,
    total_registered  INTEGER,                -- NTA official registration count
    total_appeared    INTEGER,                -- denominator for normalized_percentile
    difficulty_factor REAL,
    high_uncertainty  INTEGER DEFAULT 0,        -- 1 for disrupted cycles (e.g. 2026)
    notes             TEXT,
    source_url        TEXT,
    disruption_flag   INTEGER DEFAULT 0,        -- 1 = known disrupted cycle (wider prob bands)
    disruption_note   TEXT                      -- human-readable reason (grace marks, re-exam, …)
);

-- Phase 2: NTA category-wise totals per year (for category_percentile normalization).
CREATE TABLE IF NOT EXISTS qualifiers (
    year              INTEGER NOT NULL,
    category          TEXT NOT NULL,            -- NTA bucket: General, OBC, SC, ST, EWS, UR/EWS-PH, ...
    total_appeared    INTEGER,                  -- category appeared (from NTA press release)
    total_qualified   INTEGER,                  -- category qualified (denominator for category_percentile)
    cutoff_score      INTEGER,                  -- NTA qualifying marks (lower bound of range)
    cutoff_percentile REAL,                     -- NTA qualifying percentile criteria (50, 40, 45, ...)
    source_url        TEXT,
    PRIMARY KEY (year, category)
);

CREATE INDEX IF NOT EXISTS idx_allot_group
    ON allotments (year, round, quota_type, college_id, course, allotted_category);
CREATE INDEX IF NOT EXISTS idx_allot_rank
    ON allotments (rank);
CREATE INDEX IF NOT EXISTS idx_cutoffs_lookup
    ON cutoffs (category, quota_type, year, round);
