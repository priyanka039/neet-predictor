"""Integration tests for Phase 4 FastAPI endpoints."""
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from api.main import app  # noqa: E402
from pipeline.db import DB_PATH  # noqa: E402

pytestmark = pytest.mark.skipif(
    not DB_PATH.exists(),
    reason="neet.db required for API integration tests",
)

client = TestClient(app)


def test_predict_rank_valid():
    resp = client.post(
        "/predict/rank",
        json={"score": 650, "category": "UR", "year": 2024},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["predicted_rank"] >= 1
    assert body["predicted_percentile_low"] <= body["predicted_percentile"]
    assert body["predicted_percentile_high"] >= body["predicted_percentile"]
    assert body["predicted_percentile_high"] - body["predicted_percentile_low"] == pytest.approx(
        2 * body["confidence_interval_pp"], rel=1e-4,
    )
    assert "predicted_rank_low" not in body
    assert resp.headers.get("X-Model-Limitations") == "see /meta/data-coverage"
    assert isinstance(body["data_note"], str) and body["data_note"]


def test_predict_rank_invalid_category():
    resp = client.post(
        "/predict/rank",
        json={"score": 650, "category": "INVALID", "year": 2024},
    )
    assert resp.status_code == 422


def test_predict_colleges_valid():
    resp = client.post(
        "/predict/colleges",
        json={
            "rank": 5000,
            "category": "UR",
            "domicile_state": "Delhi",
            "quota_preference": "AIQ",
            "target_round": "R1",
            "year": 2024,
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert "tiers" in body and "metadata" in body
    tiers = body["tiers"]
    for key in ("safe", "moderate", "reach", "low_confidence"):
        assert key in tiers
    assert resp.headers.get("X-Model-Limitations") == "see /meta/data-coverage"
    if tiers["safe"]:
        row = tiers["safe"][0]
        assert "p_admit_raw" in row
        assert "p_admit_calibrated" in row
        assert "calibration_status" in row
        assert "disruption_flag" in row


def test_predict_colleges_invalid_category():
    resp = client.post(
        "/predict/colleges",
        json={
            "rank": 5000,
            "category": "NOT_A_CATEGORY",
            "domicile_state": "Delhi",
            "quota_preference": "AIQ",
            "target_round": "R1",
            "year": 2024,
        },
    )
    assert resp.status_code == 422


def test_predict_colleges_low_confidence_pwd():
    resp = client.post(
        "/predict/colleges",
        json={
            "rank": 50000,
            "category": "UR-PwD",
            "domicile_state": "Delhi",
            "quota_preference": "AIQ",
            "target_round": "R1",
            "year": 2024,
        },
    )
    assert resp.status_code == 200
    low = resp.json()["tiers"]["low_confidence"]
    assert len(low) > 0
    sample = low[0]
    assert sample["low_confidence"] is True
    assert sample["p_admit_calibrated"] is None


def test_college_history_valid():
    resp = client.get("/colleges/1/history")
    assert resp.status_code == 200
    body = resp.json()
    assert body["college_id"] == 1
    assert body["college_name"]
    assert isinstance(body["history"], list)
    if body["history"]:
        row = body["history"][0]
        for field in (
            "year", "round", "category", "quota_type",
            "closing_rank", "normalized_percentile", "disruption_flag",
        ):
            assert field in row


def test_college_history_not_found():
    resp = client.get("/colleges/999999/history")
    assert resp.status_code == 404


def test_data_coverage():
    resp = client.get("/meta/data-coverage")
    assert resp.status_code == 200
    body = resp.json()
    assert body["years_available"]
    assert body["total_colleges"] > 0
    assert body["total_cutoff_cells"] > 0
    assert body["states_covered_count"] == len(body["states_covered"])
    assert body["states_covered_count"] > 0
    assert body["calibration_status"].startswith("isotonic_fitted_on_")
    assert len(body["known_limitations"]) >= 3


def test_domicile_state_tagging():
    resp = client.post(
        "/predict/colleges",
        json={
            "rank": 5000,
            "category": "UR",
            "domicile_state": "Delhi",
            "quota_preference": "AIQ",
            "target_round": "R1",
            "year": 2024,
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["metadata"]["domicile_matches_in_response"] > 0
    all_rows = []
    for tier in body["tiers"].values():
        all_rows.extend(tier)
    assert any(r["college_state"] for r in all_rows)
    assert any(r["matches_domicile"] for r in all_rows)
    delhi_rows = [r for r in all_rows if r["matches_domicile"]]
    assert all(r["college_state"] == "Delhi" for r in delhi_rows)
