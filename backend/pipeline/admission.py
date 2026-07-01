"""Phase 3: admission probability model from historical closing percentiles.

Uses normalized_percentile only. Point estimate = recency-weighted mean (validated
baseline). Uncertainty = sigmoid band width derived from per-category backtest MAE,
widened for disruption_flag years. Cells with <3 years history or PwD categories
are flagged low_confidence.
"""
from __future__ import annotations

import math
import sqlite3
from dataclasses import dataclass, field
from typing import Any, Literal

from sklearn.isotonic import IsotonicRegression

from pipeline.backtest import (
    CellKey,
    _load_cutoffs_by_year,
    _weighted_mean_percentile,
    discover_years,
    run_fold,
    walk_forward_folds,
)

# Categories with unreliable backtest MAE (small n, high variance).
PWD_CATEGORIES = frozenset({
    "UR-PwD", "OBC-PwD", "SC-PwD", "EWS-PwD", "ST-PwD",
})

MIN_HISTORY_YEARS = 3
DISRUPTION_BAND_MULTIPLIER = 1.5
# Fixed sigmoid steepness (percentile points). Band width on mu is category-specific.
DEFAULT_SIGMOID_SCALE = 0.45

# Fold used to fit the production isotonic calibrator (non-disrupted test year).
ISOTONIC_FIT_TRAIN_YEARS: list[int] = [2021, 2022]
ISOTONIC_FIT_TEST_YEAR: int = 2023
ISOTONIC_FIT_MIN_HISTORY: int = 2  # diagnostic fold; production inference uses MIN_HISTORY_YEARS

CalibrationStatus = Literal[
    "calibrated",
    "uncalibrated_directional_only",
    "insufficient_data",
]


@dataclass(frozen=True)
class CategoryUncertainty:
    """Per-category band width (percentile points) from backtest MAE."""

    category: str
    mae_pp: float
    n_cells: int
    source_folds: int


@dataclass
class CellAdmissionModel:
    """Fitted admission model for one (college, course, category, quota, round) cell."""

    college_id: int
    college_name: str
    course: str
    category: str
    quota_type: str
    round: str
    mu: float  # expected closing normalized_percentile (weighted mean)
    scale: float  # sigmoid scale in percentile points
    band_width: float  # ± uncertainty on mu (category MAE–derived)
    n_history: int
    train_years: list[int]
    low_confidence: bool
    low_confidence_reason: str | None = None
    history: list[tuple[int, float]] = field(default_factory=list)

    def probability(self, candidate_percentile: float) -> float:
        """P(admission | candidate_percentile). Higher percentile = better rank."""
        return _sigmoid((candidate_percentile - self.mu) / self.scale)

    def probability_band(
        self, candidate_percentile: float,
    ) -> tuple[float, float]:
        """Category-aware [low, high] probability band at candidate_percentile."""
        if self.low_confidence:
            return (0.0, 1.0)
        # Uncertainty on mu: harder cutoff (mu+bw) vs easier (mu-bw).
        p_hard = _sigmoid((candidate_percentile - (self.mu + self.band_width)) / self.scale)
        p_easy = _sigmoid((candidate_percentile - (self.mu - self.band_width)) / self.scale)
        return min(p_hard, p_easy), max(p_hard, p_easy)


@dataclass
class AdmissionPrediction:
    """Output for a candidate percentile query against a cell model."""

    model: CellAdmissionModel
    candidate_percentile: float
    p_admit_raw: float
    p_admit_calibrated: float | None
    probability: float  # primary display: calibrated if available, else raw
    prob_low: float
    prob_high: float
    low_confidence: bool
    low_confidence_reason: str | None
    calibration_status: CalibrationStatus


@dataclass
class CollegeAdmissionResult:
    """Phase 4 API output contract per (college, course, category, quota, round)."""

    college_id: int
    college_name: str
    course: str
    category: str
    quota_type: str
    round: str
    target_year: int
    point_estimate_percentile: float
    p_admit_raw: float | None
    p_admit_calibrated: float | None
    confidence_band_low: float
    confidence_band_high: float
    low_confidence: bool
    calibration_status: CalibrationStatus
    disruption_flag: bool
    category_band_width: float

    def to_api_dict(self) -> dict[str, Any]:
        """JSON-serializable payload for Phase 4 endpoints."""
        return {
            "college_id": self.college_id,
            "college_name": self.college_name,
            "course": self.course,
            "category": self.category,
            "quota_type": self.quota_type,
            "round": self.round,
            "target_year": self.target_year,
            "point_estimate_percentile": round(self.point_estimate_percentile, 6),
            "p_admit_raw": (
                None if self.p_admit_raw is None
                else round(self.p_admit_raw, 6)
            ),
            "p_admit_calibrated": (
                None if self.p_admit_calibrated is None
                else round(self.p_admit_calibrated, 6)
            ),
            "confidence_band_low": round(self.confidence_band_low, 6),
            "confidence_band_high": round(self.confidence_band_high, 6),
            "low_confidence": self.low_confidence,
            "calibration_status": self.calibration_status,
            "disruption_flag": self.disruption_flag,
            "category_band_width": round(self.category_band_width, 6),
        }


@dataclass
class IsotonicCalibrator:
    """Maps raw sigmoid P(admit) to calibrated probability."""

    fitted: bool = False
    train_years: list[int] = field(default_factory=list)
    test_year: int | None = None
    n_samples: int = 0
    _model: IsotonicRegression | None = field(default=None, repr=False)

    def calibrate(self, p_raw: float) -> float:
        if not self.fitted or self._model is None:
            return p_raw
        p = float(self._model.predict([p_raw])[0])
        return max(0.0, min(1.0, p))

    def calibrate_many(self, raw_probs: list[float]) -> list[float]:
        if not self.fitted or self._model is None:
            return list(raw_probs)
        out = self._model.predict(raw_probs)
        return [max(0.0, min(1.0, float(p))) for p in out]


@dataclass
class CalibrationBin:
    bin_label: str
    pred_mean: float
    actual_rate: float
    n: int
    gap: float  # pred_mean - actual_rate


@dataclass
class CalibrationFold:
    train_years: list[int]
    test_year: int
    bins: list[CalibrationBin]
    n_eval_points: int
    mean_abs_calibration_gap: float


def _sigmoid(x: float) -> float:
    if x >= 20:
        return 1.0
    if x <= -20:
        return 0.0
    return 1.0 / (1.0 + math.exp(-x))


def resolve_calibration_status(
    low_confidence: bool,
    calibrator: IsotonicCalibrator | None,
) -> CalibrationStatus:
    if low_confidence:
        return "insufficient_data"
    if calibrator is not None and calibrator.fitted:
        return "calibrated"
    return "uncalibrated_directional_only"


# Module-level calibrator fitted on ISOTONIC_FIT_* fold; set via fit_isotonic_calibrator().
_default_isotonic_calibrator: IsotonicCalibrator | None = None


def get_isotonic_calibrator() -> IsotonicCalibrator | None:
    return _default_isotonic_calibrator


def set_isotonic_calibrator(calibrator: IsotonicCalibrator | None) -> None:
    global _default_isotonic_calibrator
    _default_isotonic_calibrator = calibrator


def _load_disruption_flags(conn: sqlite3.Connection) -> dict[int, bool]:
    rows = conn.execute(
        "SELECT year, disruption_flag FROM year_meta"
    ).fetchall()
    return {int(r["year"]): bool(r["disruption_flag"]) for r in rows}


def compute_category_mae(
    conn: sqlite3.Connection,
    *,
    decay: float = 0.5,
    round_filter: str = "R1",
    min_train_years: int = 2,
) -> dict[str, CategoryUncertainty]:
    """Derive per-category band widths from walk-forward backtest MAE.

    Uses folds with at least ``min_train_years`` of training data so UR MAE
    reflects multi-year regimes (not single-year optimistic folds).
    Per category, takes the **maximum fold MAE** (conservative band width).
    """
    years = discover_years(conn)
    if len(years) < 2:
        return {}

    fold_maes: dict[str, list[float]] = {}
    fold_counts: dict[str, int] = {}
    fold_count = 0
    for train_years, test_year in walk_forward_folds(years):
        if len(train_years) < min_train_years:
            continue
        fold = run_fold(
            conn, train_years, test_year,
            predictor="weighted_mean", decay=decay, round_filter=round_filter,
        )
        fold_count += 1
        cat_errs: dict[str, list[float]] = {}
        for p in fold.predictions:
            cat_errs.setdefault(p.category, []).append(p.abs_error)
        for cat, errs in cat_errs.items():
            mae = sum(errs) / len(errs)
            fold_maes.setdefault(cat, []).append(mae)
            fold_counts[cat] = fold_counts.get(cat, 0) + len(errs)

    out: dict[str, CategoryUncertainty] = {}
    for cat, maes in fold_maes.items():
        out[cat] = CategoryUncertainty(
            category=cat,
            mae_pp=max(maes),
            n_cells=fold_counts.get(cat, 0),
            source_folds=fold_count,
        )
    return out


def _default_category_mae(category: str) -> float:
    """Fallback when category absent from backtest (shouldn't happen for main cats)."""
    defaults = {"UR": 2.0, "OBC": 0.4, "EWS": 0.15, "SC": 0.6, "ST": 1.2}
    if category in defaults:
        return defaults[category]
    if category in PWD_CATEGORIES:
        return 8.0
    return 1.0


def fit_cell_model(
    key: CellKey,
    row: dict,
    history: list[tuple[int, float]],
    test_year: int,
    category_mae: dict[str, CategoryUncertainty],
    disruption_flags: dict[int, bool],
    *,
    decay: float = 0.5,
) -> CellAdmissionModel:
    """Fit admission model for one cell from training history."""
    college_id, course, category, quota_type, rnd = key
    mu = _weighted_mean_percentile(history, test_year, decay)

    cat_unc = category_mae.get(category)
    base_band = cat_unc.mae_pp if cat_unc else _default_category_mae(category)

    hist_pcts = [p for _, p in history]
    if len(hist_pcts) >= 2:
        mean_h = sum(hist_pcts) / len(hist_pcts)
        hist_spread = math.sqrt(
            sum((p - mean_h) ** 2 for p in hist_pcts) / len(hist_pcts)
        )
        base_band = max(base_band, hist_spread)

    if disruption_flags.get(test_year):
        base_band *= DISRUPTION_BAND_MULTIPLIER

    scale = DEFAULT_SIGMOID_SCALE
    n_hist = len(history)

    low = False
    reason: str | None = None
    if category in PWD_CATEGORIES:
        low = True
        reason = f"PwD category ({category}) — unreliable in backtests"
    elif n_hist < MIN_HISTORY_YEARS:
        low = True
        reason = f"only {n_hist} year(s) of history (need {MIN_HISTORY_YEARS})"

    return CellAdmissionModel(
        college_id=college_id,
        college_name=row["college_name"],
        course=course,
        category=category,
        quota_type=quota_type,
        round=rnd,
        mu=mu,
        scale=scale,
        band_width=base_band,
        n_history=n_hist,
        train_years=sorted(y for y, _ in history),
        low_confidence=low,
        low_confidence_reason=reason,
        history=list(history),
    )


def predict_admission(
    model: CellAdmissionModel,
    candidate_percentile: float,
    calibrator: IsotonicCalibrator | None = None,
) -> AdmissionPrediction:
    """P(admission) and category-aware band for a candidate percentile."""
    cal = calibrator if calibrator is not None else _default_isotonic_calibrator
    status_base = resolve_calibration_status(model.low_confidence, cal)

    if model.low_confidence:
        return AdmissionPrediction(
            model=model,
            candidate_percentile=candidate_percentile,
            p_admit_raw=float("nan"),
            p_admit_calibrated=None,
            probability=float("nan"),
            prob_low=0.0,
            prob_high=1.0,
            low_confidence=True,
            low_confidence_reason=model.low_confidence_reason,
            calibration_status="insufficient_data",
        )
    p_raw = model.probability(candidate_percentile)
    lo_raw, hi_raw = model.probability_band(candidate_percentile)
    p_cal = cal.calibrate(p_raw) if cal and cal.fitted else None
    lo = cal.calibrate(lo_raw) if cal and cal.fitted else lo_raw
    hi = cal.calibrate(hi_raw) if cal and cal.fitted else hi_raw
    if lo > hi:
        lo, hi = hi, lo
    p_display = p_cal if p_cal is not None else p_raw
    return AdmissionPrediction(
        model=model,
        candidate_percentile=candidate_percentile,
        p_admit_raw=p_raw,
        p_admit_calibrated=p_cal,
        probability=p_display,
        prob_low=lo,
        prob_high=hi,
        low_confidence=False,
        low_confidence_reason=None,
        calibration_status=status_base,
    )


def build_api_result(
    model: CellAdmissionModel,
    candidate_percentile: float,
    target_year: int,
    disruption_flag: bool,
    calibrator: IsotonicCalibrator | None = None,
) -> CollegeAdmissionResult:
    """Build Phase 4 API payload for one cell at a candidate percentile."""
    pred = predict_admission(model, candidate_percentile, calibrator=calibrator)
    return CollegeAdmissionResult(
        college_id=model.college_id,
        college_name=model.college_name,
        course=model.course,
        category=model.category,
        quota_type=model.quota_type,
        round=model.round,
        target_year=target_year,
        point_estimate_percentile=model.mu,
        p_admit_raw=None if math.isnan(pred.p_admit_raw) else pred.p_admit_raw,
        p_admit_calibrated=pred.p_admit_calibrated,
        confidence_band_low=pred.prob_low,
        confidence_band_high=pred.prob_high,
        low_confidence=pred.low_confidence,
        calibration_status=pred.calibration_status,
        disruption_flag=disruption_flag,
        category_band_width=model.band_width,
    )


def fit_models_for_fold(
    conn: sqlite3.Connection,
    train_years: list[int],
    test_year: int,
    category_mae: dict[str, CategoryUncertainty],
    disruption_flags: dict[int, bool],
    *,
    decay: float = 0.5,
    round_filter: str = "R1",
) -> dict[CellKey, CellAdmissionModel]:
    """Fit models for all test-year cells with training history."""
    all_years = sorted(set(train_years) | {test_year})
    by_year = _load_cutoffs_by_year(conn, all_years, round_filter)
    models: dict[CellKey, CellAdmissionModel] = {}

    for key, actual_row in by_year.get(test_year, {}).items():
        history: list[tuple[int, float]] = []
        for ty in train_years:
            row = by_year.get(ty, {}).get(key)
            if row and row["normalized_percentile"] is not None:
                history.append((ty, float(row["normalized_percentile"])))
        if not history:
            continue
        models[key] = fit_cell_model(
            key, actual_row, history, test_year,
            category_mae, disruption_flags, decay=decay,
        )
    return models


def fit_models_for_prediction(
    conn: sqlite3.Connection,
    train_years: list[int],
    predict_year: int,
    cell_source_year: int,
    category_mae: dict[str, CategoryUncertainty],
    disruption_flags: dict[int, bool],
    *,
    decay: float = 0.5,
    round_filter: str = "R1",
) -> dict[CellKey, CellAdmissionModel]:
    """Fit models for predict_year using cells from cell_source_year as universe."""
    all_years = sorted(set(train_years) | {cell_source_year})
    by_year = _load_cutoffs_by_year(conn, all_years, round_filter)
    models: dict[CellKey, CellAdmissionModel] = {}

    for key, row in by_year.get(cell_source_year, {}).items():
        history: list[tuple[int, float]] = []
        for ty in train_years:
            hist_row = by_year.get(ty, {}).get(key)
            if hist_row and hist_row["normalized_percentile"] is not None:
                history.append((ty, float(hist_row["normalized_percentile"])))
        if not history:
            continue
        models[key] = fit_cell_model(
            key, row, history, predict_year,
            category_mae, disruption_flags, decay=decay,
        )
    return models


def _eval_grid_percentiles(
    actual_closing: float,
    band_width: float,
) -> list[float]:
    """Synthetic candidate percentiles for calibration (5 points per cell)."""
    bw = max(band_width, 0.1)
    return [
        actual_closing - 2 * bw,
        actual_closing - bw,
        actual_closing,
        actual_closing + bw,
        actual_closing + 2 * bw,
    ]


def collect_calibration_pairs(
    conn: sqlite3.Connection,
    train_years: list[int],
    test_year: int,
    category_mae: dict[str, CategoryUncertainty],
    disruption_flags: dict[int, bool],
    *,
    decay: float = 0.5,
    round_filter: str = "R1",
    min_history: int = MIN_HISTORY_YEARS,
) -> tuple[list[float], list[float]]:
    """Collect (raw_sigmoid_prob, admission_outcome) pairs for calibration fitting."""
    all_years = sorted(set(train_years) | {test_year})
    by_year = _load_cutoffs_by_year(conn, all_years, round_filter)

    raw_preds: list[float] = []
    outcomes: list[float] = []

    for key, actual_row in by_year.get(test_year, {}).items():
        history: list[tuple[int, float]] = []
        for ty in train_years:
            row = by_year.get(ty, {}).get(key)
            if row and row["normalized_percentile"] is not None:
                history.append((ty, float(row["normalized_percentile"])))
        if len(history) < min_history:
            continue
        if key[2] in PWD_CATEGORIES:
            continue

        model = fit_cell_model(
            key, actual_row, history, test_year,
            category_mae, disruption_flags, decay=decay,
        )
        if model.low_confidence and min_history >= MIN_HISTORY_YEARS:
            continue

        actual_closing = float(actual_row["normalized_percentile"])
        for p_cand in _eval_grid_percentiles(actual_closing, model.band_width):
            p_cand = max(0.0, min(100.0, p_cand))
            raw_preds.append(model.probability(p_cand))
            outcomes.append(1.0 if p_cand >= actual_closing else 0.0)

    return raw_preds, outcomes


def fit_isotonic_calibrator(
    conn: sqlite3.Connection,
    train_years: list[int] | None = None,
    test_year: int | None = None,
    *,
    decay: float = 0.5,
    round_filter: str = "R1",
    min_history: int = ISOTONIC_FIT_MIN_HISTORY,
    store_as_default: bool = True,
) -> IsotonicCalibrator:
    """Fit isotonic regression: raw sigmoid output -> empirical admission rate."""
    train_years = train_years or list(ISOTONIC_FIT_TRAIN_YEARS)
    test_year = test_year or ISOTONIC_FIT_TEST_YEAR

    category_mae = compute_category_mae(conn, decay=decay, round_filter=round_filter)
    disruption_flags = _load_disruption_flags(conn)
    raw_preds, outcomes = collect_calibration_pairs(
        conn, train_years, test_year, category_mae, disruption_flags,
        decay=decay, round_filter=round_filter, min_history=min_history,
    )

    cal = IsotonicCalibrator(
        fitted=False,
        train_years=train_years,
        test_year=test_year,
        n_samples=len(raw_preds),
    )
    if len(raw_preds) < 10:
        if store_as_default:
            set_isotonic_calibrator(cal)
        return cal

    iso = IsotonicRegression(out_of_bounds="clip", y_min=0.0, y_max=1.0)
    iso.fit(raw_preds, outcomes)
    cal = IsotonicCalibrator(
        fitted=True,
        train_years=train_years,
        test_year=test_year,
        n_samples=len(raw_preds),
        _model=iso,
    )
    if store_as_default:
        set_isotonic_calibrator(cal)
    return cal


def run_calibration_fold(
    conn: sqlite3.Connection,
    train_years: list[int],
    test_year: int,
    category_mae: dict[str, CategoryUncertainty],
    disruption_flags: dict[int, bool],
    *,
    decay: float = 0.5,
    round_filter: str = "R1",
    n_bins: int = 10,
    calibrator: IsotonicCalibrator | None = None,
    use_calibrated: bool = False,
    min_history: int = MIN_HISTORY_YEARS,
) -> CalibrationFold:
    """Calibration backtest: predicted P(admit) vs empirical admission rate."""
    all_years = sorted(set(train_years) | {test_year})
    by_year = _load_cutoffs_by_year(conn, all_years, round_filter)
    models = fit_models_for_fold(
        conn, train_years, test_year, category_mae, disruption_flags,
        decay=decay, round_filter=round_filter,
    )

    preds: list[float] = []
    outcomes: list[float] = []

    for key, model in models.items():
        if min_history >= MIN_HISTORY_YEARS and model.low_confidence:
            continue
        if len(model.history) < min_history:
            continue
        if key[2] in PWD_CATEGORIES:
            continue

        actual_row = by_year[test_year][key]
        actual_closing = float(actual_row["normalized_percentile"])
        for p_cand in _eval_grid_percentiles(actual_closing, model.band_width):
            p_cand = max(0.0, min(100.0, p_cand))
            pred = predict_admission(model, p_cand, calibrator=calibrator)
            if min_history >= MIN_HISTORY_YEARS and pred.low_confidence:
                continue
            if use_calibrated:
                if pred.p_admit_calibrated is None:
                    continue
                preds.append(pred.p_admit_calibrated)
            else:
                preds.append(pred.p_admit_raw)
            outcomes.append(1.0 if p_cand >= actual_closing else 0.0)

    bins = _calibration_bins(preds, outcomes, n_bins=n_bins)
    gaps = [abs(b.gap) for b in bins if b.n > 0]
    mean_gap = sum(gaps) / len(gaps) if gaps else 0.0

    return CalibrationFold(
        train_years=train_years,
        test_year=test_year,
        bins=bins,
        n_eval_points=len(preds),
        mean_abs_calibration_gap=mean_gap,
    )


def _calibration_bins(
    preds: list[float],
    outcomes: list[float],
    *,
    n_bins: int = 10,
) -> list[CalibrationBin]:
    """Equal-width probability bins on [0, 1]."""
    bins: list[CalibrationBin] = []
    for i in range(n_bins):
        lo = i / n_bins
        hi = (i + 1) / n_bins
        idxs = [
            j for j, p in enumerate(preds)
            if lo <= p < hi or (i == n_bins - 1 and p == 1.0)
        ]
        if not idxs:
            bins.append(CalibrationBin(
                f"{lo*100:.0f}-{hi*100:.0f}%",
                pred_mean=0.0, actual_rate=0.0, n=0, gap=0.0,
            ))
            continue
        pm = sum(preds[j] for j in idxs) / len(idxs)
        ar = sum(outcomes[j] for j in idxs) / len(idxs)
        bins.append(CalibrationBin(
            bin_label=f"{lo*100:.0f}-{hi*100:.0f}%",
            pred_mean=pm,
            actual_rate=ar,
            n=len(idxs),
            gap=pm - ar,
        ))
    return bins


def find_example_cells(
    conn: sqlite3.Connection,
    *,
    round_filter: str = "R1",
    decay: float = 0.5,
) -> dict[str, AdmissionPrediction | None]:
    """Find example cells for report: high-conf UR, low-conf UR@2024, OBC/EWS."""
    years = discover_years(conn)
    if len(years) < 2:
        return {}

    category_mae = compute_category_mae(conn, decay=decay, round_filter=round_filter)
    disruption_flags = _load_disruption_flags(conn)
    train_years = [y for y in years if y < years[-1]]
    test_year = years[-1]

    models = fit_models_for_fold(
        conn, train_years, test_year, category_mae, disruption_flags,
        decay=decay, round_filter=round_filter,
    )

    examples: dict[str, AdmissionPrediction | None] = {
        "high_conf_ur": None,
        "low_conf_ur_2024": None,
        "typical_obc_ews": None,
    }

    # High-confidence UR: most history, not low_conf, AIQ quota, evaluate at mu.
    ur_candidates = [
        m for m in models.values()
        if m.category == "UR" and not m.low_confidence
        and m.quota_type == "All India" and m.n_history >= MIN_HISTORY_YEARS
    ]
    if ur_candidates:
        best = max(ur_candidates, key=lambda m: m.n_history)
        examples["high_conf_ur"] = predict_admission(best, best.mu)

    # Low-confidence UR from 2024 test perspective.
    if 2024 in years:
        tr_2024 = [y for y in years if y < 2024]
        if tr_2024:
            m2024 = fit_models_for_fold(
                conn, tr_2024, 2024, category_mae, disruption_flags,
                decay=decay, round_filter=round_filter,
            )
            ur_2024 = [
                m for m in m2024.values()
                if m.category == "UR" and m.low_confidence
            ]
            if not ur_2024:
                ur_2024 = [
                    m for m in m2024.values()
                    if m.category == "UR" and m.n_history < MIN_HISTORY_YEARS
                ]
            if ur_2024:
                pick = min(ur_2024, key=lambda m: m.n_history)
                examples["low_conf_ur_2024"] = predict_admission(pick, pick.mu)

    # Typical OBC or EWS with good history.
    for cat in ("OBC", "EWS"):
        cands = [
            m for m in models.values()
            if m.category == cat and not m.low_confidence
            and m.quota_type == "All India" and m.n_history >= MIN_HISTORY_YEARS
        ]
        if cands:
            pick = cands[0]
            examples["typical_obc_ews"] = predict_admission(pick, pick.mu)
            break

    return examples
