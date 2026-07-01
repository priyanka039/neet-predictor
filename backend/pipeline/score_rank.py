"""Score -> rank prediction via isotonic regression on NTA anchor points.

Uses verified year_meta + qualifiers marks ranges (primary NTA sources loaded in
Phase 2). Ranks are AIR against total appeared; category affects qualifying
marks anchor only, not AIR denominator (normalized_percentile uses all-India appeared).
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from sklearn.isotonic import IsotonicRegression

from pipeline.admission import compute_category_mae
from pipeline.backtest import percentile_to_rank
from pipeline.percentile import rank_to_normalized_percentile, _nta_category

# NTA qualifying percentile criteria by bucket.
_QUALIFYING_PERCENTILE: dict[str, float] = {
    "General": 50.0,
    "OBC": 40.0,
    "SC": 40.0,
    "ST": 40.0,
    "EWS": 50.0,
    "UR/EWS-PH": 45.0,
    "OBC-PH": 40.0,
    "SC-PH": 40.0,
    "ST-PH": 40.0,
}


@dataclass
class RankPrediction:
    predicted_rank: int
    predicted_percentile: float
    predicted_percentile_low: float
    predicted_percentile_high: float
    confidence_interval_pp: float
    year_disruption_flag: bool
    data_note: str
    reference_year: int  # year whose NTA stats anchored the mapping


def _anchor_points(
    conn: sqlite3.Connection,
    year: int,
    category: str,
) -> tuple[list[float], list[float], int] | None:
    """Build (scores, ranks) anchors from NTA qualifiers + year_meta."""
    appeared_row = conn.execute(
        "SELECT total_appeared FROM year_meta WHERE year = ?", (year,),
    ).fetchone()
    if appeared_row is None or appeared_row["total_appeared"] is None:
        return None
    n_app = int(appeared_row["total_appeared"])

    nta_cat = _nta_category(category)
    if not nta_cat:
        return None
    qual = conn.execute(
        "SELECT cutoff_score, cutoff_percentile FROM qualifiers "
        "WHERE year = ? AND category = ?",
        (year, nta_cat),
    ).fetchone()
    if qual is None or qual["cutoff_score"] is None:
        return None

    cutoff = int(qual["cutoff_score"])
    qual_pct = float(qual["cutoff_percentile"] or _QUALIFYING_PERCENTILE.get(nta_cat, 50.0))
    # Rank at qualifying percentile on all-India appeared pool.
    rank_at_cutoff = percentile_to_rank(qual_pct, n_app)

    scores = [0.0, float(cutoff), float(min(720, cutoff + 120)), 720.0]
    ranks = [
        float(n_app),
        rank_at_cutoff,
        max(1.0, rank_at_cutoff * 0.25),
        1.0,
    ]
    return scores, ranks, n_app


def _resolve_reference_year(conn: sqlite3.Connection, year: int) -> tuple[int, str]:
    """Pick anchor year for prediction; explicit note when extrapolating."""
    years = [
        int(r["year"])
        for r in conn.execute(
            "SELECT year FROM year_meta WHERE total_appeared IS NOT NULL ORDER BY year"
        ).fetchall()
    ]
    if not years:
        raise ValueError("No year_meta with total_appeared in database")

    if year in years:
        return year, ""

    latest = years[-1]
    if year == 2026:
        return latest, (
            f"NEET UG {year} result not yet available; estimate uses {latest} "
            f"score-rank distribution and model trained on 2021-{latest}."
        )
    return latest, (
        f"NEET UG {year} not in database; estimate uses {latest} score-rank mapping."
    )


def predict_rank_from_score(
    conn: sqlite3.Connection,
    score: int,
    category: str,
    year: int,
) -> RankPrediction:
    """Predict AIR from NEET score using isotonic regression on NTA anchors."""
    ref_year, extrap_note = _resolve_reference_year(conn, year)
    anchors = _anchor_points(conn, ref_year, category)
    if anchors is None:
        raise ValueError(
            f"No NTA score-rank anchors for year={ref_year} category={category}"
        )
    scores, ranks, n_app = anchors

    iso = IsotonicRegression(increasing=False, out_of_bounds="clip", y_min=1.0)
    iso.fit(scores, ranks)

    pred_rank_f = float(iso.predict([float(score)])[0])
    pred_rank = max(1, min(n_app, int(round(pred_rank_f))))
    pred_pct = rank_to_normalized_percentile(pred_rank, n_app) or 0.0

    cat_mae = compute_category_mae(conn)
    unc = cat_mae.get(category)
    ci_pp = unc.mae_pp if unc else 1.0

    if year == 2026:
        disruption = True
    else:
        row = conn.execute(
            "SELECT disruption_flag FROM year_meta WHERE year = ?", (year,),
        ).fetchone()
        disruption = bool(row["disruption_flag"]) if row else False

    pct_lo = max(0.0, pred_pct - ci_pp)
    pct_hi = min(100.0, pred_pct + ci_pp)

    note_parts = []
    if extrap_note:
        note_parts.append(extrap_note)
    if disruption:
        note_parts.append(
            f"Year {year} is disruption-flagged; wider uncertainty recommended."
        )
    note_parts.append(
        "Uncertainty band reported in percentile space only; rank intervals are "
        "not inverted because score-rank mapping is highly non-linear near the top."
    )
    data_note = " ".join(note_parts) if note_parts else (
        f"Based on NTA {ref_year} score-rank anchors and isotonic regression."
    )

    return RankPrediction(
        predicted_rank=pred_rank,
        predicted_percentile=round(pred_pct, 6),
        predicted_percentile_low=round(pct_lo, 6),
        predicted_percentile_high=round(pct_hi, 6),
        confidence_interval_pp=round(ci_pp, 6),
        year_disruption_flag=disruption,
        data_note=data_note,
        reference_year=ref_year,
    )
