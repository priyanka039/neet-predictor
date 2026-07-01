"""Load parsed allotment rows into SQLite and derive cutoffs.

Responsibilities:
  1. Validate rows; flag (never silently drop) rows missing rank/college/category.
  2. Resolve each college to a canonical college_id via the college_aliases table.
  3. Insert raw per-candidate allotment rows.
  4. Derive cutoffs by aggregation, grouped by allotted_category.
"""
from __future__ import annotations

import csv
import datetime as _dt
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from .scrapers.base import AllotmentRow
from .textutil import (
    extract_state_from_college_name,
    normalize_category,
    normalize_college_name,
    normalize_course,
)


@dataclass
class LoadResult:
    rows_parsed: int
    rows_valid: int
    rows_flagged: int
    allotments_inserted: int
    cutoffs_derived: int
    review_csv: Path | None


def canonical_category(raw: str) -> str:
    """Canonical category code for grouping. Falls back to raw (never loses data)."""
    vertical, is_pwd = normalize_category(raw)
    if not vertical:
        # Preserve whatever was scraped rather than guessing.
        return raw.strip().upper()
    return f"{vertical}-PwD" if is_pwd else vertical


def resolve_college(
    conn: sqlite3.Connection,
    raw_name: str,
    year: int | None,
    source: str,
    state: str | None = None,
) -> int:
    """Resolve a raw college name to a canonical college_id.

    Order: alias lookup by normalized key -> normalized-name match on colleges ->
    create new. Every DISTINCT raw spelling is recorded as its own alias row (so we
    can prove which raw strings merged across years).
    """
    norm = normalize_college_name(raw_name)

    alias = conn.execute(
        "SELECT college_id FROM college_aliases WHERE normalized_name = ? LIMIT 1",
        (norm,),
    ).fetchone()
    if alias is not None:
        college_id = int(alias["college_id"])
    else:
        college = conn.execute(
            "SELECT college_id FROM colleges WHERE normalized_name = ?",
            (norm,),
        ).fetchone()
        if college is not None:
            college_id = int(college["college_id"])
        else:
            inferred_state = state or extract_state_from_college_name(raw_name.strip())
            cur = conn.execute(
                "INSERT INTO colleges (college_name, normalized_name, state, college_type) "
                "VALUES (?, ?, ?, ?)",
                (raw_name.strip(), norm, inferred_state, None),
            )
            college_id = int(cur.lastrowid)

    # Record this exact raw spelling as an alias (idempotent on raw_name), so each
    # year's distinct string is preserved even when it merges to an existing id.
    conn.execute(
        "INSERT OR IGNORE INTO college_aliases "
        "(college_id, raw_name, normalized_name, first_seen_year, source) "
        "VALUES (?, ?, ?, ?, ?)",
        (college_id, raw_name.strip(), norm, year, source),
    )
    return college_id


def load_allotments(
    conn: sqlite3.Connection,
    rows: list[AllotmentRow],
    review_csv_path: Path,
) -> LoadResult:
    """Validate, flag, insert allotments, then derive cutoffs."""
    valid: list[AllotmentRow] = []
    flagged: list[tuple[AllotmentRow, list[str]]] = []

    for row in rows:
        missing = row.missing_critical_fields()
        if missing:
            flagged.append((row, missing))
        else:
            valid.append(row)

    review_written: Path | None = None
    if flagged:
        review_written = _write_review_csv(review_csv_path, flagged)

    inserted = 0
    for row in valid:
        college_id = resolve_college(
            conn,
            raw_name=row.raw_college_name,
            year=row.year,
            source=row.counselling_body,
        )
        conn.execute(
            "INSERT INTO allotments "
            "(rank, quota_type, college_id, course, allotted_category, "
            " candidate_category, year, round, counselling_body, source_url, scrape_date) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                row.rank,
                row.quota_type,
                college_id,
                normalize_course(row.course),
                canonical_category(row.allotted_category),
                (canonical_category(row.candidate_category) if row.candidate_category else None),
                row.year,
                row.round,
                row.counselling_body,
                row.source_url,
                row.scrape_date,
            ),
        )
        inserted += 1

    conn.commit()
    cutoffs = derive_cutoffs(conn)
    conn.commit()

    return LoadResult(
        rows_parsed=len(rows),
        rows_valid=len(valid),
        rows_flagged=len(flagged),
        allotments_inserted=inserted,
        cutoffs_derived=cutoffs,
        review_csv=review_written,
    )


def derive_cutoffs(conn: sqlite3.Connection) -> int:
    """Aggregate allotments into the cutoffs table.

    Grouping key is (college, course, quota_type, allotted_category, year, round).
    opening = min(rank), closing = max(rank), seats = count(*). Uses allotted_category
    (the seat's category), never candidate_category.
    """
    query = """
        SELECT a.college_id            AS college_id,
               c.college_name          AS college_name,
               c.state                 AS state,
               a.course                AS course,
               a.counselling_body      AS counselling_body,
               a.quota_type            AS quota_type,
               a.allotted_category     AS category,
               a.year                  AS year,
               a.round                 AS round,
               MIN(a.rank)             AS opening_rank,
               MAX(a.rank)             AS closing_rank,
               COUNT(*)                AS total_seats_category,
               MAX(a.source_url)       AS scraped_source_url,
               MAX(a.scrape_date)      AS scrape_date
        FROM allotments a
        JOIN colleges c ON c.college_id = a.college_id
        WHERE a.rank IS NOT NULL
        GROUP BY a.college_id, a.course, a.quota_type, a.allotted_category,
                 a.year, a.round
    """
    derived = 0
    for r in conn.execute(query).fetchall():
        conn.execute(
            """
            INSERT INTO cutoffs
                (college_id, college_name, course, state, counselling_body,
                 quota_type, category, year, round, opening_rank, closing_rank,
                 total_seats_category, normalized_percentile, scraped_source_url,
                 scrape_date)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?)
            ON CONFLICT (college_id, course, quota_type, category, year, round)
            DO UPDATE SET
                opening_rank = excluded.opening_rank,
                closing_rank = excluded.closing_rank,
                total_seats_category = excluded.total_seats_category,
                scraped_source_url = excluded.scraped_source_url,
                scrape_date = excluded.scrape_date
            """,
            (
                r["college_id"], r["college_name"], r["course"], r["state"],
                r["counselling_body"], r["quota_type"], r["category"], r["year"],
                r["round"], r["opening_rank"], r["closing_rank"],
                r["total_seats_category"], r["scraped_source_url"], r["scrape_date"],
            ),
        )
        derived += 1
    return derived


def log_scrape(
    conn: sqlite3.Connection,
    source_url: str,
    file_path: str,
    status: str,
    rows_parsed: int,
    rows_flagged: int,
    notes: str = "",
) -> None:
    conn.execute(
        "INSERT INTO scrape_log "
        "(source_url, scrape_date, file_path, status, rows_parsed, rows_flagged, notes) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            source_url,
            _dt.datetime.now().isoformat(timespec="seconds"),
            file_path,
            status,
            rows_parsed,
            rows_flagged,
            notes,
        ),
    )
    conn.commit()


def _write_review_csv(
    path: Path, flagged: list[tuple[AllotmentRow, list[str]]]
) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(
            [
                "missing_fields", "rank", "quota_type", "raw_college_name",
                "course", "allotted_category", "candidate_category", "year",
                "round", "source_url", "raw_cells",
            ]
        )
        for row, missing in flagged:
            writer.writerow(
                [
                    "|".join(missing), row.rank, row.quota_type,
                    row.raw_college_name, row.course, row.allotted_category,
                    row.candidate_category, row.year, row.round, row.source_url,
                    " :: ".join(row.raw.get("cells", [])),
                ]
            )
    return path
