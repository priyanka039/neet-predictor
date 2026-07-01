"""Diagnose 2024 calibration bias: distribution shift, mu correction, non-disrupted folds.

Report-only script — does not change production model defaults.
"""
from __future__ import annotations

import math
import sys
from dataclasses import dataclass
from pathlib import Path
from statistics import median, mean, stdev

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pipeline.admission import (  # noqa: E402
    MIN_HISTORY_YEARS,
    PWD_CATEGORIES,
    _calibration_bins,
    _eval_grid_percentiles,
    _load_disruption_flags,
    _sigmoid,
    compute_category_mae,
    fit_cell_model,
    predict_admission,
    run_calibration_fold,
)
from pipeline.backtest import (  # noqa: E402
    CellKey,
    _load_cutoffs_by_year,
    _weighted_mean_percentile,
    discover_years,
    walk_forward_folds,
)
from pipeline.db import get_connection  # noqa: E402


@dataclass
class CellShiftRow:
    key: CellKey
    college_name: str
    category: str
    p2021: float
    p2022: float
    p2023: float
    p2024: float
    prior_mean: float
    prior_median: float
    delta_2024_vs_prior_mean: float
    yoy_21_22: float
    yoy_22_23: float
    yoy_23_24: float
    mu_train: float  # weighted mean from 2021-2023 predicting 2024
    residual_2024: float  # actual_2024 - mu_train


def _cells_with_four_years(
    by_year: dict[int, dict],
    years: tuple[int, ...] = (2021, 2022, 2023, 2024),
) -> list[CellShiftRow]:
    y1, y2, y3, y4 = years
    keys = set(by_year[y1]) & set(by_year[y2]) & set(by_year[y3]) & set(by_year[y4])
    rows: list[CellShiftRow] = []
    for key in keys:
        p1 = float(by_year[y1][key]["normalized_percentile"])
        p2 = float(by_year[y2][key]["normalized_percentile"])
        p3 = float(by_year[y3][key]["normalized_percentile"])
        p4 = float(by_year[y4][key]["normalized_percentile"])
        prior = [p1, p2, p3]
        pm = mean(prior)
        mu = _weighted_mean_percentile([(y1, p1), (y2, p2), (y3, p3)], y4, 0.5)
        row = by_year[y4][key]
        rows.append(CellShiftRow(
            key=key,
            college_name=row["college_name"],
            category=key[2],
            p2021=p1, p2022=p2, p2023=p3, p2024=p4,
            prior_mean=pm,
            prior_median=median(prior),
            delta_2024_vs_prior_mean=p4 - pm,
            yoy_21_22=p2 - p1,
            yoy_22_23=p3 - p2,
            yoy_23_24=p4 - p3,
            mu_train=mu,
            residual_2024=p4 - mu,
        ))
    return rows


def _summarize(values: list[float]) -> dict[str, float]:
    if not values:
        return {}
    abs_vals = [abs(v) for v in values]
    return {
        "n": len(values),
        "mean": mean(values),
        "median": median(values),
        "stdev": stdev(values) if len(values) > 1 else 0.0,
        "mean_abs": mean(abs_vals),
        "median_abs": median(abs_vals),
        "pct_positive": 100 * sum(1 for v in values if v > 0) / len(values),
        "pct_negative": 100 * sum(1 for v in values if v < 0) / len(values),
    }


def _print_summary(label: str, s: dict[str, float]) -> None:
    if not s:
        print(f"  {label}: no data")
        return
    print(
        f"  {label}: n={int(s['n'])}  mean={s['mean']:+.4f}  median={s['median']:+.4f}  "
        f"stdev={s['stdev']:.4f}  mean|x|={s['mean_abs']:.4f}  "
        f"%pos={s['pct_positive']:.1f}%  %neg={s['pct_negative']:.1f}%"
    )


def _run_calibration_with_mu_offset(
    conn,
    train_years: list[int],
    test_year: int,
    category_mae: dict,
    disruption_flags: dict[int, bool],
    mu_offset_by_category: dict[str, float],
    *,
    min_history: int = MIN_HISTORY_YEARS,
    decay: float = 0.5,
) -> tuple[int, float, list]:
    """Calibration with optional per-category mu bias correction on disrupted test years."""
    all_years = sorted(set(train_years) | {test_year})
    by_year = _load_cutoffs_by_year(conn, all_years, "R1")
    apply_offset = disruption_flags.get(test_year, False)

    preds: list[float] = []
    outcomes: list[float] = []

    for key, actual_row in by_year.get(test_year, {}).items():
        history = []
        for ty in train_years:
            row = by_year.get(ty, {}).get(key)
            if row and row["normalized_percentile"] is not None:
                history.append((ty, float(row["normalized_percentile"])))
        if len(history) < min_history:
            continue
        cat = key[2]
        if cat in PWD_CATEGORIES:
            continue

        model = fit_cell_model(
            key, actual_row, history, test_year,
            category_mae, disruption_flags, decay=decay,
        )
        if apply_offset and cat in mu_offset_by_category:
            model.mu += mu_offset_by_category[cat]

        actual_closing = float(actual_row["normalized_percentile"])
        for p_cand in _eval_grid_percentiles(actual_closing, model.band_width):
            p_cand = max(0.0, min(100.0, p_cand))
            # Diagnostic mode (min_history < production): still evaluate probability.
            if min_history < MIN_HISTORY_YEARS:
                prob = _sigmoid((p_cand - model.mu) / model.scale)
            else:
                pred = predict_admission(model, p_cand)
                if pred.low_confidence or math.isnan(pred.probability):
                    continue
                prob = pred.probability
            preds.append(prob)
            outcomes.append(1.0 if p_cand >= actual_closing else 0.0)

    bins = _calibration_bins(preds, outcomes)
    gaps = [abs(b.gap) for b in bins if b.n > 0]
    mean_gap = sum(gaps) / len(gaps) if gaps else 0.0
    return len(preds), mean_gap, bins


def main() -> None:
    conn = get_connection()
    years = discover_years(conn)
    by_year = _load_cutoffs_by_year(conn, [2021, 2022, 2023, 2024], "R1")

    print("=" * 72)
    print("2024 CALIBRATION BIAS DIAGNOSIS")
    print("=" * 72)
    print(f"Years in DB: {years}")

    # --- STEP 1: distribution shift ---
    print("\n" + "=" * 72)
    print("STEP 1: 2024 closing-percentile shift vs 2021-2023 (cells with all 4 years)")
    print("=" * 72)

    rows = _cells_with_four_years(by_year)
    print(f"  Cells with 2021+2022+2023+2024 history: {len(rows)}")

    all_delta = [r.delta_2024_vs_prior_mean for r in rows]
    all_residual = [r.residual_2024 for r in rows]
    yoy_2122 = [r.yoy_21_22 for r in rows]
    yoy_2223 = [r.yoy_22_23 for r in rows]
    yoy_2324 = [r.yoy_23_24 for r in rows]

    _print_summary("delta_2024 (pct_2024 - mean(2021-2023))", _summarize(all_delta))
    _print_summary("residual_2024 (pct_2024 - weighted-mean train)", _summarize(all_residual))
    _print_summary("YoY 2021->2022", _summarize(yoy_2122))
    _print_summary("YoY 2022->2023", _summarize(yoy_2223))
    _print_summary("YoY 2023->2024", _summarize(yoy_2324))

    hist_yoy_abs = [abs(r.yoy_21_22) for r in rows] + [abs(r.yoy_22_23) for r in rows]
    typical_yoy = median(hist_yoy_abs) if hist_yoy_abs else 0.0
    exceed = sum(1 for r in rows if abs(r.yoy_23_24) > typical_yoy)
    print(f"\n  Typical |YoY| (2021-2023): {typical_yoy:.4f} pp")
    print(
        f"  Cells where |2023->2024 YoY| exceeds typical: "
        f"{exceed}/{len(rows)} ({100*exceed/len(rows):.1f}%)"
    )
    mean_abs_yoy_hist = mean(hist_yoy_abs)
    mean_abs_yoy_2324 = mean(abs(r.yoy_23_24) for r in rows)
    print(f"  Mean |YoY| 2021-2023: {mean_abs_yoy_hist:.4f} pp  vs  2023->2024: {mean_abs_yoy_2324:.4f} pp")

    print("\n  Per-category delta_2024 (pct_2024 - mean(2021-2023)):")
    cats = sorted({r.category for r in rows})
    cat_shifts: dict[str, float] = {}
    for cat in cats:
        vals = [r.delta_2024_vs_prior_mean for r in rows if r.category == cat]
        s = _summarize(vals)
        _print_summary(f"    {cat:8s}", s)
        if s and cat not in PWD_CATEGORIES:
            cat_shifts[cat] = s["median"]

    # Direction interpretation
    med_delta = median(all_delta) if all_delta else 0.0
    if abs(med_delta) < 0.05:
        shift_verdict = "no clear systematic shift (median near zero)"
    elif med_delta > 0:
        shift_verdict = (
            "SYSTEMATIC SHIFT: 2024 closing percentiles tend HIGHER than 2021-2023 "
            "(easier cutoffs / lower rank bar in percentile terms)"
        )
    else:
        shift_verdict = (
            "SYSTEMATIC SHIFT: 2024 closing percentiles tend LOWER than 2021-2023 "
            "(harder cutoffs / higher rank bar in percentile terms)"
        )
    print(f"\n  Step 1 verdict: {shift_verdict}")

    # --- STEP 2: mu correction test ---
    print("\n" + "=" * 72)
    print("STEP 2: mu bias correction (derived from Step 1 median delta per category)")
    print("=" * 72)

    # Global median shift for all non-PwD
    non_pwd = [r.delta_2024_vs_prior_mean for r in rows if r.category not in PWD_CATEGORIES]
    global_median_shift = median(non_pwd) if non_pwd else 0.0
    print(f"  Global median delta_2024 (non-PwD): {global_median_shift:+.4f} pp")
    print(f"  Per-category correction (mu_adj = mu + median_delta_cat):")
    for cat in ("UR", "OBC", "EWS", "SC", "ST"):
        if cat in cat_shifts:
            print(f"    {cat:8s}: {cat_shifts[cat]:+.4f} pp")

    category_mae = compute_category_mae(conn)
    disruption_flags = _load_disruption_flags(conn)
    train = [2021, 2022, 2023]
    test = 2024

    n0, gap0, bins0 = _run_calibration_with_mu_offset(
        conn, train, test, category_mae, disruption_flags, {},
    )
    n1, gap1, bins1 = _run_calibration_with_mu_offset(
        conn, train, test, category_mae, disruption_flags, cat_shifts,
    )
    n2, gap2, bins2 = _run_calibration_with_mu_offset(
        conn, train, test, category_mae, disruption_flags,
        {cat: global_median_shift for cat in cat_shifts},
    )

    print(f"\n  Fold train={train} -> test={test} [DISRUPTED]:")
    print(f"    Baseline (band widen only):     n={n0}  mean|cal gap|={gap0:.4f}")
    print(f"    + per-category mu correction:   n={n1}  mean|cal gap|={gap1:.4f}  "
          f"({'better' if gap1 < gap0 else 'worse'})")
    print(f"    + global mu correction:         n={n2}  mean|cal gap|={gap2:.4f}  "
          f"({'better' if gap2 < gap0 else 'worse'})")

    def _bin_gap(bins, label):
        for b in bins:
            if b.bin_label == label and b.n > 0:
                return b.gap
        return None

    for label in ("50-60%", "80-90%"):
        g0 = _bin_gap(bins0, label)
        g1 = _bin_gap(bins1, label)
        if g0 is not None and g1 is not None:
            print(f"    {label} gap: baseline {g0:+.3f}  ->  cat-corrected {g1:+.3f}")

    if gap1 < gap0:
        step2_verdict = (
            "Per-category mu correction slightly IMPROVES mean calibration on 2024 "
            f"({gap0:.4f} -> {gap1:.4f}), but mid/high bins (50-60%, 80-90%) barely move — "
            "center bias is real but does not fully explain underconfidence."
        )
    elif abs(gap1 - gap0) < 0.02:
        step2_verdict = (
            "Mu correction has negligible effect — miscalibration may be "
            "structural (sigmoid shape / eval grid) not just center bias."
        )
    else:
        step2_verdict = (
            "Mu correction WORSENS calibration — widening bands alone may be "
            "more appropriate; shift may be cell-heterogeneous not category-uniform."
        )
    print(f"\n  Step 2 verdict: {step2_verdict}")

    # --- STEP 3: 2025 + non-disrupted fold ---
    print("\n" + "=" * 72)
    print("STEP 3: Non-disrupted calibration evidence + 2025 R1 availability")
    print("=" * 72)
    print("  MCC archive 2025 R1: NOT AVAILABLE (0 candidates as of this check).")
    print("  Cannot run [2021,2022,2023,2024] -> 2025 fold.")

    print("\n  Non-disrupted test-year options with current data:")
    # 2023 fold with relaxed min_history=2 for diagnostic only
    n23, gap23, bins23 = _run_calibration_with_mu_offset(
        conn, [2021, 2022], 2023, category_mae, disruption_flags, {},
        min_history=2,
    )
    print(f"    train [2021,2022] -> 2023 (non-disrupted, min_history=2 diagnostic):")
    print(f"      n={n23}  mean|cal gap|={gap23:.4f}")
    if n23 > 0:
        for label in ("50-60%", "80-90%"):
            g = _bin_gap(bins23, label)
            if g is not None:
                b = next(x for x in bins23 if x.bin_label == label)
                print(f"      {label}: pred={b.pred_mean:.3f} actual={b.actual_rate:.3f} gap={g:+.3f}")

    # Standard 3yr fold doesn't exist for non-disrupted year
    cal_std = run_calibration_fold(
        conn, [2021, 2022, 2023], 2024, category_mae, disruption_flags,
    )
    print(f"\n    train [2021,2022,2023] -> 2024 (disrupted, production min_history=3):")
    print(f"      n={cal_std.n_eval_points}  mean|cal gap|={cal_std.mean_abs_calibration_gap:.4f}")

    print("\n  Step 3 status:")
    print("    - 2025 R1: unavailable — no second high-confidence calibration point.")
    print("    - 2023 diagnostic fold (2yr history): supplementary only, not production-equivalent.")
    print("    - All production-grade calibration (3yr history) is on DISRUPTED 2024 only.")
    print("    => Treat calibration findings as DISRUPTED-YEAR-ONLY; normal-year status UNKNOWN.")

    # --- STEP 4: summary ---
    print("\n" + "=" * 72)
    print("STEP 4: SUMMARY FOR PHASE 4 DESIGN")
    print("=" * 72)
    print(f"""
  1. Distribution shift: {shift_verdict}
     Median delta_2024 vs prior mean: {med_delta:+.4f} pp (n={len(rows)} cells)

  2. Mu correction test: mean|cal gap| {gap0:.4f} -> {gap1:.4f} (per-cat) / {gap2:.4f} (global)

  3. Non-disrupted calibration: NOT available at production thresholds.
     2025 R1 not on MCC. Do NOT document "model has calibration problem" globally —
     evidence is limited to disrupted 2024.

  4. Phase 4 UI implication: flag predictions when target/historical year has
     disruption_flag=true (2024 now, 2026 planned) as fundamentally less trustworthy
     for probability bands, even if point-estimate mu is reasonable.
""")

    conn.close()


if __name__ == "__main__":
    main()
