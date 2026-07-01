"""Evaluate isotonic calibration: fit on 2023 fold, test on 2024 fold.

Report-only — no Phase 4 API implementation.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pipeline.admission import (  # noqa: E402
    ISOTONIC_FIT_TEST_YEAR,
    ISOTONIC_FIT_TRAIN_YEARS,
    CollegeAdmissionResult,
    _calibration_bins,
    _load_disruption_flags,
    collect_calibration_pairs,
    compute_category_mae,
    fit_isotonic_calibrator,
    run_calibration_fold,
)
from pipeline.db import get_connection  # noqa: E402


def _bin_gap(bins, label: str) -> tuple[float | None, int]:
    for b in bins:
        if b.bin_label == label and b.n > 0:
            return b.gap, b.n
    return None, 0


def _print_bins(title: str, bins) -> None:
    print(f"\n  {title}")
    print(f"  {'bin':12s}  {'n':>6s}  {'pred':>8s}  {'actual':>8s}  {'gap':>8s}")
    for b in bins:
        if b.n == 0:
            print(f"  {b.bin_label:12s}  {b.n:6d}       N/A       N/A       N/A")
        else:
            print(
                f"  {b.bin_label:12s}  {b.n:6d}  {b.pred_mean:8.3f}  "
                f"{b.actual_rate:8.3f}  {b.gap:+8.3f}"
            )


def main() -> None:
    conn = get_connection()
    category_mae = compute_category_mae(conn)
    disruption_flags = _load_disruption_flags(conn)

    print("=" * 72)
    print("ISOTONIC CALIBRATION EVALUATION")
    print("=" * 72)

    # --- Fit on 2023 fold ---
    print(f"\nFIT: train={ISOTONIC_FIT_TRAIN_YEARS} -> test={ISOTONIC_FIT_TEST_YEAR}")
    calibrator = fit_isotonic_calibrator(conn, store_as_default=True)
    print(f"  fitted={calibrator.fitted}  n_samples={calibrator.n_samples}")

    raw_fit, out_fit = collect_calibration_pairs(
        conn, ISOTONIC_FIT_TRAIN_YEARS, ISOTONIC_FIT_TEST_YEAR,
        category_mae, disruption_flags, min_history=2,
    )
    cal_fit = [calibrator.calibrate(p) for p in raw_fit]
    bins_in_raw = _calibration_bins(raw_fit, out_fit)
    bins_in_cal = _calibration_bins(cal_fit, out_fit)
    gaps_in = [abs(b.gap) for b in bins_in_cal if b.n > 0]
    mean_in = sum(gaps_in) / len(gaps_in) if gaps_in else 0.0
    print(f"  In-sample (2023) mean|gap| raw: "
          f"{sum(abs(b.gap) for b in bins_in_raw if b.n>0)/max(1,sum(1 for b in bins_in_raw if b.n>0)):.4f}  "
          f"isotonic: {mean_in:.4f}")

  # --- 2024 out-of-sample ---
    train_2024 = [2021, 2022, 2023]
    test_2024 = 2024
    print(f"\nOUT-OF-SAMPLE: train={train_2024} -> test={test_2024} [DISRUPTED]")

    fold_raw = run_calibration_fold(
        conn, train_2024, test_2024, category_mae, disruption_flags,
        use_calibrated=False, calibrator=None,
    )
    fold_cal = run_calibration_fold(
        conn, train_2024, test_2024, category_mae, disruption_flags,
        use_calibrated=True, calibrator=calibrator,
    )

    g50_raw, _ = _bin_gap(fold_raw.bins, "50-60%")
    g80_raw, _ = _bin_gap(fold_raw.bins, "80-90%")
    g50_cal, _ = _bin_gap(fold_cal.bins, "50-60%")
    g80_cal, _ = _bin_gap(fold_cal.bins, "80-90%")

    print(f"\n  {'metric':28s}  {'raw sigmoid':>14s}  {'isotonic':>14s}")
    print(f"  {'mean |cal gap|':28s}  {fold_raw.mean_abs_calibration_gap:14.4f}  "
          f"{fold_cal.mean_abs_calibration_gap:14.4f}")
    print(f"  {'50-60% bin gap':28s}  {g50_raw if g50_raw is not None else float('nan'):+14.3f}  "
          f"{g50_cal if g50_cal is not None else float('nan'):+14.3f}")
    print(f"  {'80-90% bin gap':28s}  {g80_raw if g80_raw is not None else float('nan'):+14.3f}  "
          f"{g80_cal if g80_cal is not None else float('nan'):+14.3f}")
    print(f"  {'eval points':28s}  {fold_raw.n_eval_points:14d}  {fold_cal.n_eval_points:14d}")

    _print_bins("Raw sigmoid bins (2024)", fold_raw.bins)
    _print_bins("Isotonic-calibrated bins (2024)", fold_cal.bins)

    # Redistribution check: sum of |gap| across populated bins
    sum_abs_raw = sum(abs(b.gap) for b in fold_raw.bins if b.n > 0)
    sum_abs_cal = sum(abs(b.gap) for b in fold_cal.bins if b.n > 0)
    print(f"\n  Sum |gap| across populated bins: raw={sum_abs_raw:.3f}  isotonic={sum_abs_cal:.3f}")

    improved_mean = fold_cal.mean_abs_calibration_gap < fold_raw.mean_abs_calibration_gap
    improved_50 = g50_cal is not None and g50_raw is not None and abs(g50_cal) < abs(g50_raw)
    improved_80 = g80_cal is not None and g80_raw is not None and abs(g80_cal) < abs(g80_raw)

    print("\n" + "=" * 72)
    print("API OUTPUT CONTRACT (Phase 4 spec — not implemented yet)")
    print("=" * 72)
    sample = CollegeAdmissionResult(
        college_id=1,
        college_name="Example College",
        course="MBBS",
        category="UR",
        quota_type="All India",
        round="R1",
        target_year=2024,
        point_estimate_percentile=99.5,
        p_admit_raw=0.42,
        p_admit_calibrated=0.78,
        confidence_band_low=0.15,
        confidence_band_high=0.92,
        low_confidence=False,
        calibration_status="calibrated",
        disruption_flag=True,
        category_band_width=2.9,
    )
    for k, v in sample.to_api_dict().items():
        print(f"  {k}: {v}")

    print("\n" + "=" * 72)
    print("VERDICT")
    print("=" * 72)
    print(f"  Mid-range 50-60% gap improved on 2024 OOS: {'YES' if improved_50 else 'NO'}")
    print(f"  80-90% gap improved on 2024 OOS: {'YES' if improved_80 else 'NO'}")
    print(f"  Mean |cal gap| improved on 2024 OOS: {'YES' if improved_mean else 'NO'}")
    in_sample_near_zero = mean_in < 0.05
    print(f"  2023 in-sample near-perfect after isotonic: {'YES' if in_sample_near_zero else 'NO'} "
          f"(mean|gap|={mean_in:.4f})")

    if improved_mean and (improved_50 or improved_80):
        trustworthy = "CONDITIONAL YES"
        reason = (
            "Isotonic helps OOS on 2024 but calibrator is fit on a single non-disrupted "
            "fold — use with disruption_flag + calibration_status caveats."
        )
    elif improved_mean:
        trustworthy = "NO (partial)"
        reason = "Mean gap improved but mid-range bins may still be miscalibrated."
    else:
        trustworthy = "NO"
        reason = "2023 calibrator does not generalize to 2024; need more calibration folds."

    if in_sample_near_zero and not improved_mean:
        reason += " Strong in-sample fit on 2023 suggests overfitting to one fold."

    print(f"\n  Trustworthy enough for API with caveats? {trustworthy}")
    print(f"  {reason}")

    conn.close()


if __name__ == "__main__":
    main()
