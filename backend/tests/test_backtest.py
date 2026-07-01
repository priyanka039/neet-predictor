"""Tests for cross-year backtest harness."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pipeline.backtest import (  # noqa: E402
    _linear_trend_extrapolate,
    _weighted_mean_percentile,
    predict_percentile,
    run_fold,
)
from pipeline.db import get_connection, init_db  # noqa: E402


def test_weighted_mean_single_year():
    assert _weighted_mean_percentile([(2023, 99.5)], 2024, 0.5) == 99.5


def test_weighted_mean_two_years():
    # 2024 test: 2023 weight decay^1=0.5, 2022 weight decay^2=0.25
    hist = [(2022, 90.0), (2023, 96.0)]
    pred = _weighted_mean_percentile(hist, 2024, decay=0.5)
    expected = (90.0 * 0.25 + 96.0 * 0.5) / (0.25 + 0.5)
    assert pred == pytest.approx(expected)


def test_linear_trend_two_points():
    hist = [(2022, 90.0), (2023, 96.0)]
    pred = _linear_trend_extrapolate(hist, 2024)
    assert pred == pytest.approx(102.0)


def test_predict_trend_fallback_single_year():
    hist = [(2023, 99.0)]
    pred, method = predict_percentile(hist, 2024, predictor="trend", decay=0.5)
    assert method == "trend_fallback"
    assert pred == pytest.approx(99.0)


def test_predict_trend_two_years():
    hist = [(2022, 90.0), (2023, 96.0)]
    pred, method = predict_percentile(hist, 2024, predictor="trend")
    assert method == "trend"
    assert pred == pytest.approx(102.0)


def test_run_fold_on_fixture(tmp_path):
    db = tmp_path / "t.db"
    init_db(db)
    conn = get_connection(db)
    conn.execute(
        "INSERT INTO colleges (college_name, normalized_name) VALUES ('A','a')"
    )
    cid = conn.execute("SELECT college_id FROM colleges").fetchone()["college_id"]
    for year, pct in [(2023, 99.0), (2024, 98.5)]:
        conn.execute(
            "INSERT INTO cutoffs "
            "(college_id, college_name, course, counselling_body, quota_type, "
            " category, year, round, closing_rank, normalized_percentile) "
            "VALUES (?, 'A', 'MBBS', 'MCC', 'AIQ', 'UR', ?, 'R1', 100, ?)",
            (cid, year, pct),
        )
    conn.commit()

    fold = run_fold(conn, [2023], 2024)
    conn.close()
    assert len(fold.predictions) == 1
    assert fold.predictions[0].predicted_pct == pytest.approx(99.0)
    assert fold.predictions[0].abs_error == pytest.approx(0.5)
