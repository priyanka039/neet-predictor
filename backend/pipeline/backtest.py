"""Cross-year backtest: predict closing normalized_percentile from prior years.

Uses normalized_percentile (AIR vs total appeared) as the sole modeling input —
never category_percentile (approximate proxy only).

Predictors (select via ``predictor`` param):
  - ``weighted_mean``: recency-weighted mean of prior years' closing percentiles.
  - ``trend``: linear trend across >=2 prior years, extrapolated one year forward;
    falls back to weighted_mean when only one prior year exists for the cell.
"""
from __future__ import annotations

import math
import sqlite3
from dataclasses import dataclass, field
from typing import Literal

PredictorType = Literal["weighted_mean", "trend"]

CellKey = tuple[int, str, str, str, str]  # college_id, course, cat, quota, round


@dataclass
class CellPrediction:
    college_id: int
    college_name: str
    course: str
    category: str
    quota_type: str
    round: str
    year: int
    actual_pct: float
    predicted_pct: float
    abs_error: float
    train_years: list[int]
    predictor_used: str = "weighted_mean"  # weighted_mean | trend | trend_fallback
    actual_rank: int | None = None
    predicted_rank: float | None = None
    relative_rank_error: float | None = None  # |pred - actual| / actual
    log_rank_error: float | None = None  # |ln(pred) - ln(actual)|


@dataclass
class BacktestFold:
    train_years: list[int]
    test_year: int
    predictor: PredictorType = "weighted_mean"
    predictions: list[CellPrediction] = field(default_factory=list)
    skipped_no_history: int = 0
    skipped_no_actual: int = 0
    cells_trend: int = 0
    cells_trend_fallback: int = 0

    @property
    def mae(self) -> float | None:
        if not self.predictions:
            return None
        return sum(p.abs_error for p in self.predictions) / len(self.predictions)

    @property
    def median_ae(self) -> float | None:
        if not self.predictions:
            return None
        errs = sorted(p.abs_error for p in self.predictions)
        n = len(errs)
        mid = n // 2
        if n % 2:
            return errs[mid]
        return (errs[mid - 1] + errs[mid]) / 2


def percentile_to_rank(pct: float, total_appeared: int) -> float:
    """Inverse of rank_to_normalized_percentile (continuous, not rounded)."""
    return total_appeared * (1.0 - pct / 100.0) + 1.0


def _load_year_appeared(conn: sqlite3.Connection) -> dict[int, int]:
    return {
        int(r["year"]): int(r["total_appeared"])
        for r in conn.execute(
            "SELECT year, total_appeared FROM year_meta "
            "WHERE total_appeared IS NOT NULL"
        ).fetchall()
    }


def _weighted_mean_percentile(
    history: list[tuple[int, float]],
    test_year: int,
    decay: float,
) -> float:
    """Recency-weighted mean; most recent training year gets weight 1.0."""
    if len(history) == 1:
        return history[0][1]
    total_w = 0.0
    total = 0.0
    for year, pct in history:
        w = decay ** (test_year - year)
        total_w += w
        total += w * pct
    return total / total_w


def _linear_trend_extrapolate(
    history: list[tuple[int, float]],
    test_year: int,
) -> float:
    """Fit pct = a + b*year via least squares; predict at test_year."""
    points = sorted(history, key=lambda x: x[0])
    if len(points) == 2:
        y1, p1 = points[0]
        y2, p2 = points[1]
        b = (p2 - p1) / (y2 - y1)
        a = p2 - b * y2
        return a + b * test_year
    n = len(points)
    xs = [float(y) for y, _ in points]
    ys = [p for _, p in points]
    x_mean = sum(xs) / n
    y_mean = sum(ys) / n
    num = sum((xs[i] - x_mean) * (ys[i] - y_mean) for i in range(n))
    den = sum((xs[i] - x_mean) ** 2 for i in range(n))
    if den == 0:
        return ys[-1]
    b = num / den
    a = y_mean - b * x_mean
    return a + b * test_year


def predict_percentile(
    history: list[tuple[int, float]],
    test_year: int,
    *,
    predictor: PredictorType = "weighted_mean",
    decay: float = 0.5,
) -> tuple[float, str]:
    """Return (predicted_percentile, method_used).

    method_used is one of: weighted_mean, trend, trend_fallback.
    """
    if predictor == "weighted_mean":
        return _weighted_mean_percentile(history, test_year, decay), "weighted_mean"

    if len(history) >= 2:
        return _linear_trend_extrapolate(history, test_year), "trend"
    return _weighted_mean_percentile(history, test_year, decay), "trend_fallback"


def _load_cutoffs_by_year(
    conn: sqlite3.Connection,
    years: list[int],
    round_filter: str | None = None,
) -> dict[int, dict[CellKey, dict]]:
    """Map year -> cell key -> cutoff row dict."""
    out: dict[int, dict[CellKey, dict]] = {y: {} for y in years}
    for year in years:
        sql = (
            "SELECT college_id, college_name, course, category, quota_type, round, "
            "       normalized_percentile, closing_rank "
            "FROM cutoffs WHERE year = ? AND normalized_percentile IS NOT NULL"
        )
        params: list = [year]
        if round_filter:
            sql += " AND round = ?"
            params.append(round_filter)
        for r in conn.execute(sql, params).fetchall():
            key: CellKey = (
                int(r["college_id"]),
                r["course"],
                r["category"],
                r["quota_type"],
                r["round"],
            )
            out[year][key] = dict(r)
    return out


def run_fold(
    conn: sqlite3.Connection,
    train_years: list[int],
    test_year: int,
    *,
    predictor: PredictorType = "weighted_mean",
    decay: float = 0.5,
    round_filter: str | None = "R1",
) -> BacktestFold:
    """Train on train_years, predict test_year closing normalized_percentile."""
    if not train_years:
        raise ValueError("train_years must be non-empty")

    all_years = sorted(set(train_years) | {test_year})
    by_year = _load_cutoffs_by_year(conn, all_years, round_filter)
    year_appeared = _load_year_appeared(conn)
    test_appeared = year_appeared.get(test_year)
    fold = BacktestFold(
        train_years=sorted(train_years),
        test_year=test_year,
        predictor=predictor,
    )

    test_cells = by_year.get(test_year, {})
    for key, actual_row in test_cells.items():
        actual_pct = actual_row["normalized_percentile"]
        if actual_pct is None:
            fold.skipped_no_actual += 1
            continue

        history: list[tuple[int, float]] = []
        for ty in train_years:
            row = by_year.get(ty, {}).get(key)
            if row and row["normalized_percentile"] is not None:
                history.append((ty, float(row["normalized_percentile"])))

        if not history:
            fold.skipped_no_history += 1
            continue

        pred, method = predict_percentile(
            history, test_year, predictor=predictor, decay=decay,
        )
        if method == "trend":
            fold.cells_trend += 1
        elif method == "trend_fallback":
            fold.cells_trend_fallback += 1

        err = abs(pred - float(actual_pct))

        actual_rank = actual_row.get("closing_rank")
        pred_rank: float | None = None
        rel_err: float | None = None
        log_err: float | None = None
        if test_appeared and actual_rank is not None and int(actual_rank) > 0:
            pred_rank = percentile_to_rank(pred, test_appeared)
            act = int(actual_rank)
            rel_err = abs(pred_rank - act) / act
            if pred_rank > 0:
                log_err = abs(math.log(pred_rank) - math.log(act))

        fold.predictions.append(
            CellPrediction(
                college_id=key[0],
                college_name=actual_row["college_name"],
                course=key[1],
                category=key[2],
                quota_type=key[3],
                round=key[4],
                year=test_year,
                actual_pct=float(actual_pct),
                predicted_pct=pred,
                abs_error=err,
                train_years=sorted(train_years),
                predictor_used=method,
                actual_rank=int(actual_rank) if actual_rank is not None else None,
                predicted_rank=pred_rank,
                relative_rank_error=rel_err,
                log_rank_error=log_err,
            )
        )
    return fold


def mae_by_group(
    predictions: list[CellPrediction],
    attr: str,
) -> dict[str, tuple[float, int]]:
    """MAE and cell count grouped by prediction attribute (category or quota_type)."""
    buckets: dict[str, list[float]] = {}
    for p in predictions:
        val = getattr(p, attr)
        buckets.setdefault(val, []).append(p.abs_error)
    return {
        k: (sum(v) / len(v), len(v))
        for k, v in sorted(buckets.items(), key=lambda x: -len(x[1]))
    }


def metric_by_category(
    predictions: list[CellPrediction],
    categories: list[str],
    metric: str,
) -> dict[str, tuple[float | None, int]]:
    """Per-category mean of abs_error, relative_rank_error, or log_rank_error."""
    buckets: dict[str, list[float]] = {c: [] for c in categories}
    for p in predictions:
        if p.category not in buckets:
            continue
        if metric == "percentile":
            buckets[p.category].append(p.abs_error)
        elif metric == "relative_rank":
            if p.relative_rank_error is not None:
                buckets[p.category].append(p.relative_rank_error)
        elif metric == "log_rank":
            if p.log_rank_error is not None:
                buckets[p.category].append(p.log_rank_error)
    out: dict[str, tuple[float | None, int]] = {}
    for cat in categories:
        vals = buckets[cat]
        out[cat] = (sum(vals) / len(vals) if vals else None, len(vals))
    return out


def walk_forward_folds(years: list[int]) -> list[tuple[list[int], int]]:
    """All prior years -> each test year (standard walk-forward)."""
    folds: list[tuple[list[int], int]] = []
    for i, test_year in enumerate(years[1:], start=1):
        folds.append((years[:i], test_year))
    return folds


def discover_years(conn: sqlite3.Connection) -> list[int]:
    rows = conn.execute(
        "SELECT DISTINCT year FROM cutoffs "
        "WHERE normalized_percentile IS NOT NULL ORDER BY year"
    ).fetchall()
    return [int(r["year"]) for r in rows]
