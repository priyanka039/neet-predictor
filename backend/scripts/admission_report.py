"""Phase 3 admission-probability model report (no API/frontend).

Prints model structure, category MAE–derived bands, calibration backtest,
and example outputs across confidence levels.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pipeline.admission import (  # noqa: E402
    MIN_HISTORY_YEARS,
    PWD_CATEGORIES,
    compute_category_mae,
    find_example_cells,
    run_calibration_fold,
    _load_disruption_flags,
)
from pipeline.backtest import discover_years, walk_forward_folds  # noqa: E402
from pipeline.db import get_connection, migrate_schema  # noqa: E402


def _print_model_structure() -> None:
    print("=" * 72)
    print("MODEL STRUCTURE")
    print("=" * 72)
    print("""
  Input per cell: historical closing normalized_percentile (2021-2024 R1).

  Point estimate (mu):
    Recency-weighted mean of prior years' closing percentiles (decay=0.5).
    Same validated baseline as Phase 3 backtest harness.

  Probability curve:
    P(admission | candidate_percentile p) = sigmoid((p - mu) / scale)
    Higher percentile = better rank = higher admission probability.
    At p = mu, P = 0.50 (borderline vs historical cutoff expectation).

  Scale (steepness):
    Fixed at 0.45 percentile points (same curve steepness all categories).

  Band width (category-aware uncertainty on mu):
    max(per-category backtest MAE, historical closing std)
    x 1.5 if test/target year has disruption_flag=true
    UR ~1.9pp vs OBC ~0.4pp vs EWS ~0.15pp (recomputed as years are added)

  Confidence band at candidate p:
    [sigmoid((p - (mu+bw))/scale), sigmoid((p - (mu-bw))/scale)]
    low_confidence cells -> [0, 1] (no false precision)

  low_confidence when:
    - fewer than 3 years of history, OR
    - PwD categories: """ + ", ".join(sorted(PWD_CATEGORIES)) + f"""
    (min history = {MIN_HISTORY_YEARS} years)
""")


def _print_category_bands(conn) -> None:
    print("=" * 72)
    print("CATEGORY BAND WIDTHS (derived from backtest MAE, max fold MAE)")
    print("=" * 72)
    mae = compute_category_mae(conn)
    print(f"  {'category':10s}  {'MAE (pp)':>10s}  {'cells':>8s}  {'folds':>6s}")
    for cat in sorted(mae.keys(), key=lambda c: -mae[c].mae_pp):
        u = mae[cat]
        print(f"  {u.category:10s}  {u.mae_pp:10.4f}  {u.n_cells:8d}  {u.source_folds:6d}")
    for highlight in ("UR", "OBC", "EWS", "SC"):
        if highlight in mae:
            print(f"  >> {highlight} band_width = {mae[highlight].mae_pp:.4f} pp")


def _print_disruption_flags(conn) -> None:
    print("\n" + "=" * 72)
    print("DISRUPTION FLAGS (year_meta)")
    print("=" * 72)
    rows = conn.execute(
        "SELECT year, disruption_flag, disruption_note FROM year_meta ORDER BY year"
    ).fetchall()
    for r in rows:
        flag = "YES" if r["disruption_flag"] else "no"
        note = (r["disruption_note"] or "")[:100]
        print(f"  {r['year']}: disruption={flag}  {note}")


def _print_calibration(conn, *, min_train_years: int = 2) -> None:
    print("\n" + "=" * 72)
    print("CALIBRATION BACKTEST (predicted P vs empirical admission rate)")
    print("=" * 72)
    years = discover_years(conn)
    category_mae = compute_category_mae(conn)
    disruption_flags = _load_disruption_flags(conn)

    for train_years, test_year in walk_forward_folds(years):
        if len(train_years) < min_train_years:
            print(f"\n  Fold train={train_years} -> {test_year}: skipped (<{min_train_years} train years)")
            continue
        cal = run_calibration_fold(
            conn, train_years, test_year, category_mae, disruption_flags,
        )
        if cal.n_eval_points == 0:
            print(f"\n  Fold train={train_years} -> test={test_year}: "
                  f"no high-confidence eval points (all cells <{MIN_HISTORY_YEARS}yr history or PwD)")
            continue
        disrupted = disruption_flags.get(test_year, False)
        print(f"\n  Fold train={train_years} -> test={test_year}"
              f"{'  [DISRUPTED YEAR]' if disrupted else ''}")
        print(f"  eval points: {cal.n_eval_points}  "
              f"mean |calibration gap|: {cal.mean_abs_calibration_gap:.4f}")
        print(f"  {'bin':12s}  {'n':>6s}  {'pred mean':>10s}  {'actual %':>10s}  {'gap':>8s}")
        for b in cal.bins:
            if b.n == 0:
                print(f"  {b.bin_label:12s}  {b.n:6d}  {'N/A':>10s}  {'N/A':>10s}  {'N/A':>8s}")
            else:
                print(
                    f"  {b.bin_label:12s}  {b.n:6d}  {b.pred_mean:10.3f}  "
                    f"{b.actual_rate:10.3f}  {b.gap:+8.3f}"
                )
        # Highlight 80-90% bucket specifically.
        for b in cal.bins:
            if b.bin_label == "80-90%":
                print(f"  >> 80-90% bucket: predicted {b.pred_mean:.1%}, "
                      f"actual {b.actual_rate:.1%}, n={b.n}, gap={b.gap:+.3f}")


def _print_example(pred_label: str, pred) -> None:
    print(f"\n  --- {pred_label} ---")
    if pred is None:
        print("    (no suitable cell found)")
        return
    m = pred.model
    print(f"    {m.college_name[:60]}")
    print(f"    {m.course} | {m.category} | {m.quota_type} | {m.round}")
    print(f"    train years: {m.train_years}  (n={m.n_history})")
    print(f"    mu={m.mu:.4f}  scale={m.scale:.4f}  band_width={m.band_width:.4f} pp")
    print(f"    low_confidence={m.low_confidence}"
          + (f"  ({m.low_confidence_reason})" if m.low_confidence_reason else ""))
    if pred.low_confidence:
        print(f"    candidate_pct={pred.candidate_percentile:.4f}")
        print(f"    probability: N/A (low confidence)  band=[0, 1]")
    else:
        print(f"    candidate_pct={pred.candidate_percentile:.4f}")
        print(f"    P(admit)={pred.probability:.3f}  band=[{pred.prob_low:.3f}, {pred.prob_high:.3f}]")
        bw = m.band_width
        for delta, label in [(-bw, f"at mu-{bw:.2f}"), (0, "at mu"), (bw, f"at mu+{bw:.2f}")]:
            p = pred.candidate_percentile + delta
            pr = m.probability(p)
            lo, hi = m.probability_band(p)
            print(f"      {label:12s} (p={p:.2f}): P={pr:.3f}  band=[{lo:.3f}, {hi:.3f}]")


def _print_examples(conn) -> None:
    print("\n" + "=" * 72)
    print("EXAMPLE OUTPUTS")
    print("=" * 72)
    examples = find_example_cells(conn)
    _print_example("High-confidence UR cell", examples.get("high_conf_ur"))
    _print_example("Low-confidence UR cell (2024 target)", examples.get("low_conf_ur_2024"))
    _print_example("Typical OBC/EWS cell", examples.get("typical_obc_ews"))


def main() -> None:
    conn = get_connection()
    migrate_schema(conn)
    conn.commit()

    years = discover_years(conn)
    print("PHASE 3 — ADMISSION PROBABILITY MODEL REPORT")
    print(f"Years in DB: {years}")
    print(f"Round: R1\n")

    _print_model_structure()
    _print_disruption_flags(conn)
    _print_category_bands(conn)
    _print_calibration(conn)
    _print_examples(conn)
    conn.close()


if __name__ == "__main__":
    main()
