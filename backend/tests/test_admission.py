"""Tests for Phase 3 admission probability model."""
import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pipeline.admission import fit_cell_model, predict_admission, _sigmoid  # noqa: E402


def test_sigmoid_midpoint():
    assert _sigmoid(0) == pytest.approx(0.5)


def test_probability_at_mu_is_half():
    key = (1, "MBBS", "UR", "All India", "R1")
    row = {"college_name": "Test College"}
    history = [(2021, 99.0), (2022, 98.0), (2023, 99.5)]
    model = fit_cell_model(
        key, row, history, 2024,
        category_mae={"UR": type("U", (), {"mae_pp": 2.0})()},
        disruption_flags={2024: True},
    )
    assert model.probability(model.mu) == pytest.approx(0.5)


def test_ur_wider_band_than_obc():
    key = (1, "MBBS", "UR", "All India", "R1")
    row = {"college_name": "Test College"}
    history = [(2021, 99.0), (2022, 98.0), (2023, 99.5)]
    cat_mae = {
        "UR": type("U", (), {"mae_pp": 2.0})(),
        "OBC": type("U", (), {"mae_pp": 0.4})(),
    }
    ur = fit_cell_model(key, row, history, 2024, cat_mae, {2024: False})
    obc = fit_cell_model(
        (1, "MBBS", "OBC", "All India", "R1"), row, history, 2024, cat_mae, {2024: False},
    )
    assert ur.band_width > obc.band_width


def test_low_confidence_pwd():
    key = (1, "MBBS", "UR-PwD", "All India", "R1")
    row = {"college_name": "Test College"}
    history = [(2021, 50.0), (2022, 55.0), (2023, 52.0)]
    model = fit_cell_model(key, row, history, 2024, {}, {})
    assert model.low_confidence
    pred = predict_admission(model, 60.0)
    assert pred.low_confidence
    assert math.isnan(pred.p_admit_raw)
    assert pred.p_admit_calibrated is None
    assert pred.calibration_status == "insufficient_data"
    assert pred.prob_low == 0.0 and pred.prob_high == 1.0


def test_low_confidence_short_history():
    key = (1, "MBBS", "UR", "All India", "R1")
    row = {"college_name": "Test College"}
    history = [(2023, 99.0)]
    model = fit_cell_model(key, row, history, 2024, {"UR": type("U", (), {"mae_pp": 2.0})()}, {})
    assert model.low_confidence
    assert model.n_history == 1


def test_api_result_contract_fields():
    from pipeline.admission import CollegeAdmissionResult

    r = CollegeAdmissionResult(
        college_id=1,
        college_name="X",
        course="MBBS",
        category="UR",
        quota_type="All India",
        round="R1",
        target_year=2024,
        point_estimate_percentile=99.0,
        p_admit_raw=0.5,
        p_admit_calibrated=0.7,
        confidence_band_low=0.2,
        confidence_band_high=0.9,
        low_confidence=False,
        calibration_status="calibrated",
        disruption_flag=True,
        category_band_width=1.9,
    )
    d = r.to_api_dict()
    assert d["calibration_status"] == "calibrated"
    assert d["p_admit_calibrated"] == 0.7
    assert "point_estimate_percentile" in d
