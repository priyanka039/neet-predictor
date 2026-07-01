"""Backtest cross-year closing-percentile predictions (Phase 3 validation harness).

Compares predictors side-by-side on walk-forward folds:
  - weighted_mean: recency-weighted mean of prior years
  - trend: linear trend extrapolation (>=2 prior years), else weighted-mean fallback

Primary input: normalized_percentile only (never category_percentile).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pipeline.backtest import (  # noqa: E402
    BacktestFold,
    discover_years,
    mae_by_group,
    metric_by_category,
    run_fold,
    walk_forward_folds,
)
from pipeline.db import get_connection  # noqa: E402

COMPARE_CATEGORIES = ["UR", "OBC", "EWS", "SC"]
PREDICTORS = ["weighted_mean", "trend"]


def _category_mae(fold: BacktestFold, cat: str) -> tuple[float | None, int]:
    vals = [p.abs_error for p in fold.predictions if p.category == cat]
    if not vals:
        return None, 0
    return sum(vals) / len(vals), len(vals)


def _print_predictor_summary(fold: BacktestFold) -> None:
    label = fold.predictor.replace("_", " ")
    print(f"\n  --- {label} ---")
    print(f"  cells evaluated       : {len(fold.predictions)}")
    print(f"  skipped (no history)  : {fold.skipped_no_history}")
    print(f"  skipped (no actual %) : {fold.skipped_no_actual}")
    if fold.predictor == "trend":
        print(f"  cells via trend fit   : {fold.cells_trend}")
        print(f"  cells via fallback    : {fold.cells_trend_fallback}")

    if fold.mae is None:
        print("  MAE: N/A")
        return

    print(f"  MAE (percentile pts)  : {fold.mae:.4f}")
    print(f"  median |error|        : {fold.median_ae:.4f}")

    print("\n  By category (percentile-point MAE):")
    for cat, (mae, n) in mae_by_group(fold.predictions, "category").items():
        marker = "  <-- UR" if cat == "UR" else ""
        print(f"    {cat:8s}  MAE={mae:7.4f}  n={n}{marker}")


def _print_fold_comparison(
    folds_by_predictor: dict[str, BacktestFold],
    train_years: list[int],
    test_year: int,
) -> None:
    print(f"\n{'=' * 72}")
    print(f"FOLD: train={train_years}  ->  test={test_year}")
    print(f"{'=' * 72}")

    for pred in PREDICTORS:
        _print_predictor_summary(folds_by_predictor[pred])

    wm = folds_by_predictor["weighted_mean"]
    tr = folds_by_predictor["trend"]
    if wm.mae is not None and tr.mae is not None:
        delta = tr.mae - wm.mae
        sign = "better" if delta < 0 else "worse"
        print(f"\n  Overall MAE delta (trend - weighted_mean): {delta:+.4f} pp ({sign})")

    print("\n  UR category comparison:")
    print(f"    {'predictor':16s}  {'MAE (pp)':>10s}  {'rel rank':>10s}  {'n':>5s}")
    for pred in PREDICTORS:
        f = folds_by_predictor[pred]
        ur_mae, ur_n = _category_mae(f, "UR")
        rel = metric_by_category(f.predictions, ["UR"], "relative_rank")["UR"]
        ur_mae_s = f"{ur_mae:.4f}" if ur_mae is not None else "N/A"
        rel_s = f"{rel[0]:.4f}" if rel[0] is not None else "N/A"
        print(f"    {pred:16s}  {ur_mae_s:>10s}  {rel_s:>10s}  {ur_n:5d}")

    print("\n  Category MAE side-by-side (weighted_mean vs trend):")
    print(f"    {'cat':8s}  {'wm MAE':>10s}  {'tr MAE':>10s}  {'delta':>10s}")
    cats_seen = sorted({
        p.category for f in folds_by_predictor.values() for p in f.predictions
    })
    for cat in cats_seen:
        wm_m, wm_n = _category_mae(folds_by_predictor["weighted_mean"], cat)
        tr_m, tr_n = _category_mae(folds_by_predictor["trend"], cat)
        if wm_m is None and tr_m is None:
            continue
        wm_s = f"{wm_m:.4f}" if wm_m is not None else "N/A"
        tr_s = f"{tr_m:.4f}" if tr_m is not None else "N/A"
        if wm_m is not None and tr_m is not None:
            d = tr_m - wm_m
            d_s = f"{d:+.4f}"
        else:
            d_s = "N/A"
        print(f"    {cat:8s}  {wm_s:>10s}  {tr_s:>10s}  {d_s:>10s}")


def _print_final_verdict(all_folds: list[tuple[list[int], int, dict[str, BacktestFold]]]) -> None:
    print(f"\n{'=' * 72}")
    print("PREDICTOR COMPARISON SUMMARY (all folds)")
    print(f"{'=' * 72}")
    print(f"  {'Fold':28s}  {'wm MAE':>8s}  {'tr MAE':>8s}  {'wm UR':>8s}  {'tr UR':>8s}")
    wm_ur_worst = 0.0
    for train_years, test_year, by_pred in all_folds:
        wm = by_pred["weighted_mean"]
        tr = by_pred["trend"]
        wm_ur, _ = _category_mae(wm, "UR")
        tr_ur, _ = _category_mae(tr, "UR")
        if wm_ur is not None and wm_ur > wm_ur_worst:
            wm_ur_worst = wm_ur
        fold_label = f"train {train_years} -> {test_year}"
        wm_s = f"{wm.mae:.4f}" if wm.mae else "N/A"
        tr_s = f"{tr.mae:.4f}" if tr.mae else "N/A"
        wm_ur_s = f"{wm_ur:.4f}" if wm_ur is not None else "N/A"
        tr_ur_s = f"{tr_ur:.4f}" if tr_ur is not None else "N/A"
        print(f"  {fold_label:28s}  {wm_s:>8s}  {tr_s:>8s}  {wm_ur_s:>8s}  {tr_ur_s:>8s}")


def main() -> None:
    ap = argparse.ArgumentParser(description="Backtest closing-percentile predictions")
    ap.add_argument(
        "--predictor",
        choices=["both", "weighted_mean", "trend"],
        default="both",
        help="which predictor(s) to run (default: both side-by-side)",
    )
    ap.add_argument(
        "--test-year", type=int, default=None,
        help="single fold: year to predict",
    )
    ap.add_argument(
        "--train-years", type=int, nargs="*", default=None,
        help="single fold: training years",
    )
    ap.add_argument(
        "--decay", type=float, default=0.5,
        help="recency decay for weighted mean / fallback (default 0.5)",
    )
    ap.add_argument("--round", default="R1", help="round filter (default R1)")
    args = ap.parse_args()

    conn = get_connection()
    years = discover_years(conn)
    conn.close()

    if len(years) < 2:
        print(f"Need >=2 years with normalized_percentile; found {years}")
        sys.exit(1)

    predictors = PREDICTORS if args.predictor == "both" else [args.predictor]

    print("BACKTEST COMPARISON — normalized_percentile (cross-year comparable)")
    print(f"Round filter: {args.round}")
    print(f"Years in DB: {years}")
    print(f"Predictors: {', '.join(predictors)}")

    conn = get_connection()
    try:
        if args.test_year is not None or args.train_years is not None:
            test_year = args.test_year or years[-1]
            train_years = sorted(args.train_years) if args.train_years else [
                y for y in years if y < test_year
            ]
            by_pred = {}
            for pred in predictors:
                by_pred[pred] = run_fold(
                    conn, train_years, test_year,
                    predictor=pred, decay=args.decay,
                    round_filter=args.round or None,
                )
            if len(predictors) == 1:
                _print_predictor_summary(by_pred[predictors[0]])
            else:
                _print_fold_comparison(by_pred, train_years, test_year)
        else:
            fold_specs = walk_forward_folds(years)
            all_results: list[tuple[list[int], int, dict[str, BacktestFold]]] = []
            for train_years, test_year in fold_specs:
                by_pred = {}
                for pred in predictors:
                    by_pred[pred] = run_fold(
                        conn, train_years, test_year,
                        predictor=pred, decay=args.decay,
                        round_filter=args.round or None,
                    )
                all_results.append((train_years, test_year, by_pred))
                if len(predictors) == 1:
                    _print_predictor_summary(by_pred[predictors[0]])
                else:
                    _print_fold_comparison(by_pred, train_years, test_year)
            if len(predictors) == 2 and len(all_results) >= 1:
                _print_final_verdict(all_results)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
