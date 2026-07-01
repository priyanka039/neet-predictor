"""Business logic for Phase 4 API endpoints."""
from __future__ import annotations

import sqlite3
from typing import Any

from pipeline.admission import (
    CollegeAdmissionResult,
    build_api_result,
    compute_category_mae,
    fit_isotonic_calibrator,
    fit_models_for_prediction,
    get_isotonic_calibrator,
    _load_disruption_flags,
)
from pipeline.backtest import discover_years
from pipeline.db import (
    get_connection,
    has_prediction_data,
    init_db,
    resolve_db_path,
)
from pipeline.percentile import rank_to_normalized_percentile
from pipeline.textutil import normalize_state_name

AIQ_QUOTA = "All India"
ROUND_MAP = {"R1": "R1", "R2": "R2", "mopup": "MOPUP"}


def _load_college_states(conn: sqlite3.Connection) -> dict[int, str | None]:
    return {
        int(r["college_id"]): r["state"]
        for r in conn.execute("SELECT college_id, state FROM colleges").fetchall()
    }


def _domicile_matches(college_state: str | None, domicile_state: str) -> bool:
    if not college_state:
        return False
    norm_dom = normalize_state_name(domicile_state)
    if norm_dom is None:
        return False
    return college_state == norm_dom


def ensure_calibrator(conn: sqlite3.Connection) -> None:
    if get_isotonic_calibrator() is None or not get_isotonic_calibrator().fitted:
        fit_isotonic_calibrator(conn, store_as_default=True)


def get_db() -> sqlite3.Connection:
    return get_connection()


def require_prediction_data(conn: sqlite3.Connection) -> None:
    if not has_prediction_data(conn):
        raise ValueError(
            "Prediction database is empty on this server. "
            "Upload your local data/neet.db file — see DEPLOY.md in the repo root."
        )


def resolve_model_years(conn: sqlite3.Connection, target_year: int) -> tuple[list[int], dict[str, Any]]:
    """Training years available and metadata for extrapolated target years."""
    years = discover_years(conn)
    if target_year in years:
        train = [y for y in years if y < target_year]
        return train, {
            "target_year": target_year,
            "model_train_years": train,
            "data_years_available": years,
            "extrapolated": False,
            "note": None,
        }
    train = list(years)
    note = (
        f"NEET UG {target_year} allotment data not available; predictions use model "
        f"trained on {train[0]}-{train[-1]} with {train[-1]} as reference year."
    )
    if target_year == 2026:
        note = (
            f"NEET UG 2026 result not yet available; predictions use model trained on "
            f"{train[0]}-{train[-1]}. 2025 R1 not yet on MCC."
        )
    return train, {
        "target_year": target_year,
        "model_train_years": train,
        "data_years_available": years,
        "extrapolated": True,
        "note": note,
    }


def rank_to_percentile(conn: sqlite3.Connection, rank: int, year: int) -> tuple[float, int]:
    ref_year = year
    row = conn.execute(
        "SELECT total_appeared FROM year_meta WHERE year = ?", (year,),
    ).fetchone()
    if row is None or row["total_appeared"] is None:
        years = discover_years(conn)
        ref_year = years[-1]
        row = conn.execute(
            "SELECT total_appeared FROM year_meta WHERE year = ?", (ref_year,),
        ).fetchone()
    n_app = int(row["total_appeared"])
    pct = rank_to_normalized_percentile(rank, n_app)
    if pct is None:
        raise ValueError(f"Invalid rank {rank} for appeared={n_app}")
    return pct, ref_year


def predict_colleges(
    conn: sqlite3.Connection,
    rank: int,
    category: str,
    domicile_state: str,
    quota_preference: str,
    target_round: str,
    year: int,
) -> tuple[dict[str, list[tuple[CollegeAdmissionResult, str | None, bool]]], dict[str, Any]]:
    require_prediction_data(conn)
    ensure_calibrator(conn)
    calibrator = get_isotonic_calibrator()
    train_years, meta = resolve_model_years(conn, year)
    if not train_years:
        raise ValueError(f"No training years before target_year={year}")

    candidate_pct, ref_year = rank_to_percentile(conn, rank, year)
    norm_domicile = normalize_state_name(domicile_state)
    meta["candidate_percentile"] = candidate_pct
    meta["domicile_state"] = domicile_state
    meta["domicile_state_normalized"] = norm_domicile
    meta["quota_preference"] = quota_preference

    if quota_preference == "state":
        meta["state_quota_warning"] = (
            "State quota data not ingested; no colleges returned."
        )
        meta["domicile_filter_applied"] = bool(norm_domicile)
        return {"safe": [], "moderate": [], "reach": [], "low_confidence": []}, meta

    college_states = _load_college_states(conn)
    round_db = ROUND_MAP.get(target_round, target_round.upper())
    category_mae = compute_category_mae(conn)
    disruption_flags = _load_disruption_flags(conn)

    years = discover_years(conn)
    if year in years:
        train_years = [y for y in years if y < year]
        cell_source_year = year
        predict_year = year
    else:
        train_years = list(years)
        cell_source_year = years[-1]
        predict_year = year

    disruption = disruption_flags.get(predict_year, False)
    if predict_year == 2026:
        disruption = True
    elif predict_year not in disruption_flags and year == predict_year:
        disruption = disruption_flags.get(cell_source_year, False)

    models = fit_models_for_prediction(
        conn, train_years, predict_year, cell_source_year,
        category_mae, disruption_flags, round_filter=round_db,
    )

    results: list[tuple[CollegeAdmissionResult, str | None, bool]] = []
    for key, model in models.items():
        if model.category != category:
            continue
        if quota_preference in ("AIQ", "both") and model.quota_type != AIQ_QUOTA:
            continue
        if model.round != round_db:
            continue
        c_state = college_states.get(model.college_id)
        dom_match = _domicile_matches(c_state, domicile_state)
        results.append((
            build_api_result(
                model, candidate_pct, year,
                disruption_flag=disruption,
                calibrator=calibrator,
            ),
            c_state,
            dom_match,
        ))

    domicile_matches = sum(1 for _, _, m in results if m)
    meta["domicile_filter_applied"] = False
    meta["domicile_filter_note"] = (
        "AIQ returns all-India colleges; domicile_state tags matches_domicile per college."
    )
    meta["domicile_matches_in_response"] = domicile_matches

    tiers: dict[str, list[tuple[CollegeAdmissionResult, str | None, bool]]] = {
        "safe": [], "moderate": [], "reach": [], "low_confidence": [],
    }
    for r, c_state, dom_match in results:
        if r.low_confidence or r.p_admit_calibrated is None:
            tiers["low_confidence"].append((r, c_state, dom_match))
            continue
        p = r.p_admit_calibrated
        if p >= 0.80:
            tiers["safe"].append((r, c_state, dom_match))
        elif p >= 0.40:
            tiers["moderate"].append((r, c_state, dom_match))
        else:
            tiers["reach"].append((r, c_state, dom_match))

    for k in ("safe", "moderate", "reach", "low_confidence"):
        if k == "low_confidence":
            tiers[k].sort(key=lambda x: (x[0].p_admit_raw or 0), reverse=True)
        else:
            tiers[k].sort(key=lambda x: x[0].p_admit_calibrated or 0, reverse=True)

    return tiers, meta


def college_history(conn: sqlite3.Connection, college_id: int) -> dict[str, Any]:
    college = conn.execute(
        "SELECT college_name FROM colleges WHERE college_id = ?", (college_id,),
    ).fetchone()
    if college is None:
        return {}

    disruption_by_year = {
        int(r["year"]): bool(r["disruption_flag"])
        for r in conn.execute(
            "SELECT year, disruption_flag FROM year_meta"
        ).fetchall()
    }

    rows = conn.execute(
        "SELECT year, round, category, quota_type, closing_rank, normalized_percentile "
        "FROM cutoffs WHERE college_id = ? ORDER BY year, round, category",
        (college_id,),
    ).fetchall()

    return {
        "college_id": college_id,
        "college_name": college["college_name"],
        "history": [
            {
                "year": int(r["year"]),
                "round": r["round"],
                "category": r["category"],
                "quota_type": r["quota_type"],
                "closing_rank": r["closing_rank"],
                "normalized_percentile": r["normalized_percentile"],
                "disruption_flag": disruption_by_year.get(int(r["year"]), False),
            }
            for r in rows
        ],
    }


def data_coverage(conn: sqlite3.Connection) -> dict[str, Any]:
    years = [
        int(r["year"])
        for r in conn.execute(
            "SELECT DISTINCT year FROM cutoffs "
            "WHERE normalized_percentile IS NOT NULL ORDER BY year"
        ).fetchall()
    ]
    states = [
        r["state"]
        for r in conn.execute(
            "SELECT DISTINCT state FROM colleges WHERE state IS NOT NULL "
            "AND state != '' ORDER BY state"
        ).fetchall()
    ]
    total_colleges = conn.execute("SELECT COUNT(*) c FROM colleges").fetchone()["c"]
    total_cells = conn.execute("SELECT COUNT(*) c FROM cutoffs").fetchone()["c"]

    cal = get_isotonic_calibrator()
    if has_prediction_data(conn):
        if cal is None or not cal.fitted:
            fit_isotonic_calibrator(conn, store_as_default=True)
            cal = get_isotonic_calibrator()
        cal_status = (
            f"isotonic_fitted_on_{cal.test_year}"
            if cal and cal.fitted
            else "not_fitted"
        )
    else:
        cal_status = "not_fitted_no_data"

    limitations = [
        "2025 R1 data not yet available on MCC",
        "State quota data not yet ingested (AIQ only)",
        "PwD categories flagged low_confidence due to small n",
        (
            "50-60% probability bin underconfident by ~0.25 — "
            "treat mid-range probabilities as directional only"
        ),
        "2024 and 2026 are disruption-flagged years",
    ]
    if not has_prediction_data(conn):
        limitations.insert(
            0,
            "DATABASE EMPTY: upload data/neet.db to this server (see DEPLOY.md)",
        )

    return {
        "years_available": years,
        "states_covered": states,
        "states_covered_count": len(states),
        "total_colleges": total_colleges,
        "total_cutoff_cells": total_cells,
        "calibration_status": cal_status,
        "known_limitations": limitations,
    }
