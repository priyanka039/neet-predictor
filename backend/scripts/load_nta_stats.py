"""Load verified NTA year_meta + qualifiers rows (Phase 2).

Default is --dry-run: prints every figure + source for review, inserts nothing.
Pass --commit only after human approval of the figures in pipeline/nta_stats.py.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pipeline.db import get_connection, migrate_schema  # noqa: E402
from pipeline.nta_stats import CATEGORY_TOTALS, YEAR_TOTALS  # noqa: E402
from pipeline.percentile import backfill_cutoff_percentiles  # noqa: E402


def _print_review() -> None:
    print("=" * 72)
    print("NTA FIGURES FOR REVIEW (primary sources only — NOT YET INSERTED)")
    print("=" * 72)
    for y in YEAR_TOTALS:
        print(f"\nYear {y.year}:")
        print(f"  registered : {y.total_registered:,}")
        print(f"  appeared   : {y.total_appeared:,}  <- normalized_percentile denominator")
        print(f"  qualified  : {y.total_qualified:,}")
        print(f"  source     : {y.source_url}")
        if y.notes:
            print(f"  notes      : {y.notes}")

    print("\n--- Category breakdown (appeared / qualified) ---")
    for c in CATEGORY_TOTALS:
        app = f"{c.total_appeared:,}" if c.total_appeared is not None else "NULL (not in NTA table)"
        print(
            f"  {c.year} {c.category:12s}  appeared={app}  "
            f"qualified={c.total_qualified:,}  "
            f"qual%ile={c.cutoff_percentile}  marks>={c.cutoff_score}"
        )
        print(f"      source: {c.source_url}")


def _load(commit: bool) -> None:
    _print_review()
    if not commit:
        print("\n[DRY RUN] No database changes. Re-run with --commit to insert.")
        return

    conn = get_connection()
    migrate_schema(conn)
    for y in YEAR_TOTALS:
        conn.execute(
            "INSERT INTO year_meta "
            "(year, total_registered, total_appeared, difficulty_factor, "
            " high_uncertainty, notes, source_url) "
            "VALUES (?, ?, ?, NULL, 0, ?, ?) "
            "ON CONFLICT (year) DO UPDATE SET "
            "  total_registered = excluded.total_registered, "
            "  total_appeared = excluded.total_appeared, "
            "  notes = excluded.notes, "
            "  source_url = excluded.source_url",
            (y.year, y.total_registered, y.total_appeared, y.notes, y.source_url),
        )
    for c in CATEGORY_TOTALS:
        appeared = c.total_appeared
        conn.execute(
            "INSERT INTO qualifiers "
            "(year, category, total_appeared, total_qualified, "
            " cutoff_score, cutoff_percentile, source_url) "
            "VALUES (?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT (year, category) DO UPDATE SET "
            "  total_appeared = excluded.total_appeared, "
            "  total_qualified = excluded.total_qualified, "
            "  cutoff_score = excluded.cutoff_score, "
            "  cutoff_percentile = excluded.cutoff_percentile, "
            "  source_url = excluded.source_url",
            (
                c.year, c.category, appeared, c.total_qualified,
                c.cutoff_score, c.cutoff_percentile, c.source_url,
            ),
        )
    conn.commit()

    updated, missing = backfill_cutoff_percentiles(conn)
    conn.commit()
    conn.close()
    print(f"\n[COMMITTED] year_meta={len(YEAR_TOTALS)} rows, "
          f"qualifiers={len(CATEGORY_TOTALS)} rows")
    print(f"Backfilled percentiles on {updated} cutoff rows "
          f"({missing} rows lacked year_meta for their year).")


def main() -> None:
    ap = argparse.ArgumentParser(description="Load NTA stats for Phase 2 percentiles")
    ap.add_argument(
        "--commit", action="store_true",
        help="insert into DB + backfill cutoffs (default: dry-run review only)",
    )
    args = ap.parse_args()
    _load(commit=args.commit)


if __name__ == "__main__":
    main()
