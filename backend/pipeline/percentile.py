"""Phase 2: rank -> percentile normalization for cross-year comparison.

normalized_percentile
    AIR vs total candidates APPEARED that year (single NTA denominator).
    Matches NTA's definition directionally: lower rank (better) -> higher percentile.

category_percentile
    APPROXIMATE PROXY ONLY — not a true category-internal percentile. AIR is
    all-India; the denominator is the NTA category *qualified* pool. The value is
    only loosely meaningful when AIR happens to be small relative to that pool;
    NULL when AIR exceeds it. Phase 3 modeling must use normalized_percentile as
    the primary cross-year input, not category_percentile. A true category-internal
    rank can be derived later from the allotments table if needed.
"""
from __future__ import annotations

import sqlite3

# Map our cutoff/allotted_category codes -> NTA qualifiers.category bucket.
_CUTOFF_TO_NTA: dict[str, str] = {
    "UR": "General",
    "OBC": "OBC",
    "SC": "SC",
    "ST": "ST",
    "EWS": "EWS",
    "UR-PWD": "UR/EWS-PH",
    "OBC-PWD": "OBC-PH",
    "SC-PWD": "SC-PH",
    "ST-PWD": "ST-PH",
}


def _nta_category(cutoff_category: str) -> str | None:
    return _CUTOFF_TO_NTA.get(cutoff_category.strip().upper())


def rank_to_normalized_percentile(rank: int | None, total_appeared: int | None) -> float | None:
    """Convert AIR to cross-year comparable percentile using total appeared.

    Formula (rank 1 = best):
        100 * (total_appeared - rank + 1) / total_appeared
  Clamped to [0, 100]. Returns None if inputs missing or invalid.
    """
    if rank is None or total_appeared is None or total_appeared <= 0:
        return None
    if rank < 1 or rank > total_appeared:
        return None
    return round(100.0 * (total_appeared - rank + 1) / total_appeared, 6)


def rank_to_category_percentile(
    rank: int | None,
    cutoff_category: str,
    year: int,
    conn: sqlite3.Connection,
) -> float | None:
    """AIR-proxy percentile vs the NTA qualified pool for this seat category.

    Returns None when no verified qualifier row exists for (year, category).
    """
    nta_cat = _nta_category(cutoff_category)
    if not nta_cat:
        return None
    row = conn.execute(
        "SELECT total_qualified FROM qualifiers WHERE year = ? AND category = ?",
        (year, nta_cat),
    ).fetchone()
    if row is None or row["total_qualified"] is None:
        return None
    n_qual = int(row["total_qualified"])
    return rank_to_normalized_percentile(rank, n_qual)


def backfill_cutoff_percentiles(conn: sqlite3.Connection) -> tuple[int, int]:
    """Populate normalized_percentile and category_percentile on all cutoffs.

    Returns (rows_updated, rows_missing_year_meta).
    """
    years = {
        int(r["year"]): r["total_appeared"]
        for r in conn.execute(
            "SELECT year, total_appeared FROM year_meta WHERE total_appeared IS NOT NULL"
        ).fetchall()
    }
    rows = conn.execute(
        "SELECT cutoff_id, closing_rank, category, year FROM cutoffs"
    ).fetchall()

    updated = 0
    missing_meta = 0
    for r in rows:
        year = int(r["year"])
        rank = r["closing_rank"]
        n_app = years.get(year)
        norm = rank_to_normalized_percentile(rank, n_app)
        cat = rank_to_category_percentile(rank, r["category"], year, conn)
        if n_app is None:
            missing_meta += 1
        conn.execute(
            "UPDATE cutoffs SET normalized_percentile = ?, category_percentile = ? "
            "WHERE cutoff_id = ?",
            (norm, cat, r["cutoff_id"]),
        )
        updated += 1
    return updated, missing_meta
