"""Tests for Phase 2 percentile normalization."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pipeline.db import get_connection, init_db  # noqa: E402
from pipeline.percentile import (  # noqa: E402
    backfill_cutoff_percentiles,
    rank_to_category_percentile,
    rank_to_normalized_percentile,
)


def test_rank_to_normalized_percentile_best_and_worst():
  # NTA-style: rank 1 ~ 100%, rank N ~ 0%
    n = 2_038_596
    assert rank_to_normalized_percentile(1, n) == pytest.approx(100.0, rel=1e-4)
    assert rank_to_normalized_percentile(n, n) == pytest.approx(100.0 / n, rel=1e-2)
    mid = rank_to_normalized_percentile(500_000, n)
    assert mid is not None and 70 < mid < 80


def test_rank_to_normalized_percentile_invalid():
    assert rank_to_normalized_percentile(None, 100) is None
    assert rank_to_normalized_percentile(0, 100) is None
    assert rank_to_normalized_percentile(101, 100) is None


def test_backfill_percentiles(tmp_path):
    db = tmp_path / "t.db"
    init_db(db)
    conn = get_connection(db)
    conn.execute(
        "INSERT INTO colleges (college_name, normalized_name) VALUES ('c','c')"
    )
    cid = conn.execute("SELECT college_id FROM colleges").fetchone()["college_id"]
    conn.execute(
        "INSERT INTO year_meta (year, total_appeared) VALUES (2024, 2333162)"
    )
    conn.execute(
        "INSERT INTO qualifiers (year, category, total_qualified) "
        "VALUES (2024, 'General', 333929)"
    )
    conn.execute(
        "INSERT INTO cutoffs "
        "(college_id, college_name, course, counselling_body, quota_type, "
        " category, year, round, closing_rank) "
        "VALUES (?, 'c', 'MBBS', 'MCC', 'AIQ', 'UR', 2024, 'R1', 47)",
        (cid,),
    )
    conn.commit()

    updated, missing = backfill_cutoff_percentiles(conn)
    conn.commit()
    assert updated == 1
    assert missing == 0

    row = conn.execute(
        "SELECT normalized_percentile, category_percentile FROM cutoffs"
    ).fetchone()
    assert row["normalized_percentile"] is not None
    assert row["category_percentile"] is not None
    # rank 47 out of 2.3M -> very high normalized percentile
    assert row["normalized_percentile"] > 99.9
    conn.close()
