"""Phase 4 FastAPI application."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware

from api.rate_limit import RateLimitMiddleware
from api.schemas import (
    CollegeAdmissionResultSchema,
    CollegeHistoryResponse,
    CollegeHistoryYearRow,
    CollegeTiersResponse,
    DataCoverageResponse,
    PredictCollegesRequest,
    PredictCollegesResponse,
    PredictRankRequest,
    PredictRankResponse,
)
from api.services import (
    college_history,
    data_coverage,
    ensure_calibrator,
    get_db,
    predict_colleges,
    require_prediction_data,
)
from pipeline.admission import CollegeAdmissionResult
from pipeline.db import get_connection, has_prediction_data, init_db, resolve_db_path
from pipeline.score_rank import predict_rank_from_score

logger = logging.getLogger("uvicorn.error")

LIMITATIONS_HEADER = "see /meta/data-coverage"


def _with_limitations_header(response: Response) -> None:
    response.headers["X-Model-Limitations"] = LIMITATIONS_HEADER


def _to_schema(
    result: CollegeAdmissionResult,
    college_state: str | None,
    matches_domicile: bool,
) -> CollegeAdmissionResultSchema:
    return CollegeAdmissionResultSchema(
        **result.to_api_dict(),
        college_state=college_state,
        matches_domicile=matches_domicile,
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    db_path = init_db(resolve_db_path())
    conn = get_connection()
    try:
        if has_prediction_data(conn):
            ensure_calibrator(conn)
        else:
            logger.warning(
                "Database at %s has no prediction data. "
                "Upload your local data/neet.db — see DEPLOY.md.",
                db_path,
            )
    finally:
        conn.close()
    yield


app = FastAPI(
    title="NEET UG College Predictor API",
    version="0.4.0",
    description=(
        "Internal/beta API for rank and college admission probability predictions. "
        "Serves numeric probabilities and metadata only — no user-facing labels."
    ),
    lifespan=lifespan,
)

app.add_middleware(RateLimitMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", summary="Liveness and database status")
def health() -> dict:
    conn = get_db()
    try:
        ready = has_prediction_data(conn)
    finally:
        conn.close()
    return {
        "status": "ok" if ready else "degraded",
        "database_path": str(resolve_db_path()),
        "prediction_data_ready": ready,
    }


@app.post(
    "/predict/rank",
    response_model=PredictRankResponse,
    summary="Predict rank from NEET score",
)
def post_predict_rank(body: PredictRankRequest, response: Response) -> PredictRankResponse:
    _with_limitations_header(response)
    conn = get_db()
    try:
        require_prediction_data(conn)
        pred = predict_rank_from_score(
            conn, body.score, body.category.value, body.year,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        conn.close()
    return PredictRankResponse(
        predicted_rank=pred.predicted_rank,
        predicted_percentile=pred.predicted_percentile,
        predicted_percentile_low=pred.predicted_percentile_low,
        predicted_percentile_high=pred.predicted_percentile_high,
        confidence_interval_pp=pred.confidence_interval_pp,
        year_disruption_flag=pred.year_disruption_flag,
        data_note=pred.data_note,
    )


@app.post(
    "/predict/colleges",
    response_model=PredictCollegesResponse,
    summary="Predict college admission probabilities by rank",
)
def post_predict_colleges(
    body: PredictCollegesRequest, response: Response,
) -> PredictCollegesResponse:
    _with_limitations_header(response)
    conn = get_db()
    try:
        tiers, meta = predict_colleges(
            conn,
            rank=body.rank,
            category=body.category.value,
            domicile_state=body.domicile_state,
            quota_preference=body.quota_preference.value,
            target_round=body.target_round.value,
            year=body.year,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        conn.close()

    return PredictCollegesResponse(
        tiers=CollegeTiersResponse(
            safe=[_to_schema(r, st, dm) for r, st, dm in tiers["safe"]],
            moderate=[_to_schema(r, st, dm) for r, st, dm in tiers["moderate"]],
            reach=[_to_schema(r, st, dm) for r, st, dm in tiers["reach"]],
            low_confidence=[
                _to_schema(r, st, dm) for r, st, dm in tiers["low_confidence"]
            ],
        ),
        metadata=meta,
    )


@app.get(
    "/colleges/{college_id}/history",
    response_model=CollegeHistoryResponse,
    summary="Historical cutoffs for a college",
)
def get_college_history(college_id: int) -> CollegeHistoryResponse:
    conn = get_db()
    try:
        data = college_history(conn, college_id)
    finally:
        conn.close()
    if not data:
        raise HTTPException(status_code=404, detail=f"college_id {college_id} not found")
    return CollegeHistoryResponse(
        college_id=data["college_id"],
        college_name=data["college_name"],
        history=[CollegeHistoryYearRow(**row) for row in data["history"]],
    )


@app.get(
    "/meta/data-coverage",
    response_model=DataCoverageResponse,
    summary="Data coverage and known limitations",
)
def get_data_coverage() -> DataCoverageResponse:
    conn = get_db()
    try:
        cov = data_coverage(conn)
    finally:
        conn.close()
    return DataCoverageResponse(**cov)
