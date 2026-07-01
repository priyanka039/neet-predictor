"""Pydantic v2 request/response models for Phase 4 API."""
from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, StrictInt, StrictStr


class StrictModel(BaseModel):
    """Strict primitives (StrictInt/StrictStr); enums accept validated string values."""

    model_config = ConfigDict(extra="forbid")


class CategoryEnum(str, Enum):
    UR = "UR"
    OBC = "OBC"
    EWS = "EWS"
    SC = "SC"
    ST = "ST"
    UR_PWD = "UR-PwD"
    OBC_PWD = "OBC-PwD"
    SC_PWD = "SC-PwD"
    ST_PWD = "ST-PwD"
    EWS_PWD = "EWS-PwD"


class QuotaPreferenceEnum(str, Enum):
    AIQ = "AIQ"
    STATE = "state"
    BOTH = "both"


class TargetRoundEnum(str, Enum):
    R1 = "R1"
    R2 = "R2"
    MOPUP = "mopup"


class PredictRankRequest(StrictModel):
    score: StrictInt = Field(..., ge=0, le=720, description="NEET UG score out of 720")
    category: CategoryEnum = Field(..., description="Seat category code")
    year: StrictInt = Field(..., ge=2021, le=2030, description="Target exam year")


class PredictRankResponse(StrictModel):
    predicted_rank: StrictInt = Field(
        ..., ge=1, description="Point-estimate AIR from isotonic score-rank mapping"
    )
    predicted_percentile: float = Field(
        ..., description="Normalized percentile vs total appeared (all-India)"
    )
    predicted_percentile_low: float = Field(
        ..., description="Lower percentile bound (symmetric ± confidence_interval_pp)"
    )
    predicted_percentile_high: float = Field(
        ..., description="Upper percentile bound (symmetric ± confidence_interval_pp)"
    )
    confidence_interval_pp: float = Field(
        ..., description="Category-derived percentile uncertainty half-width (+/- pp)"
    )
    year_disruption_flag: bool = Field(
        ..., description="True if target year is flagged disrupted in year_meta"
    )
    data_note: StrictStr = Field(
        ..., description="Machine-readable provenance / extrapolation note"
    )


class PredictCollegesRequest(StrictModel):
    rank: StrictInt = Field(..., ge=1, description="NEET UG All India Rank")
    category: CategoryEnum
    domicile_state: StrictStr = Field(
        ..., min_length=1, description="Candidate domicile state (metadata; state quota N/A)"
    )
    quota_preference: QuotaPreferenceEnum
    target_round: TargetRoundEnum
    year: StrictInt = Field(..., ge=2021, le=2030)


class CollegeAdmissionResultSchema(StrictModel):
    """Mirrors pipeline.admission.CollegeAdmissionResult.to_api_dict() fields."""

    college_id: StrictInt
    college_name: StrictStr
    course: StrictStr
    category: StrictStr
    quota_type: StrictStr
    round: StrictStr
    target_year: StrictInt
    point_estimate_percentile: float
    p_admit_raw: float | None
    p_admit_calibrated: float | None
    confidence_band_low: float
    confidence_band_high: float
    low_confidence: bool
    calibration_status: StrictStr
    disruption_flag: bool
    category_band_width: float
    college_state: StrictStr | None = Field(
        None, description="College location state/UT inferred from MCC address"
    )
    matches_domicile: bool = Field(
        False,
        description="True when college_state matches requested domicile_state",
    )


class CollegeTiersResponse(StrictModel):
    safe: list[CollegeAdmissionResultSchema] = Field(
        default_factory=list,
        description="p_admit_calibrated >= 0.80 (low_confidence excluded from tier)",
    )
    moderate: list[CollegeAdmissionResultSchema] = Field(
        default_factory=list,
        description="0.40 <= p_admit_calibrated < 0.80",
    )
    reach: list[CollegeAdmissionResultSchema] = Field(
        default_factory=list,
        description="p_admit_calibrated < 0.40",
    )
    low_confidence: list[CollegeAdmissionResultSchema] = Field(
        default_factory=list,
        description="Cells with insufficient history or PwD — p_admit_calibrated null",
    )


class PredictCollegesResponse(StrictModel):
    tiers: CollegeTiersResponse
    metadata: dict[str, Any] = Field(
        ...,
        description="Response-level provenance (model years, extrapolation, etc.)",
    )


class CollegeHistoryYearRow(StrictModel):
    year: StrictInt
    round: StrictStr
    category: StrictStr
    quota_type: StrictStr
    closing_rank: StrictInt | None
    normalized_percentile: float | None
    disruption_flag: bool


class CollegeHistoryResponse(StrictModel):
    college_id: StrictInt
    college_name: StrictStr
    history: list[CollegeHistoryYearRow]


class DataCoverageResponse(StrictModel):
    years_available: list[StrictInt]
    states_covered: list[StrictStr]
    states_covered_count: StrictInt = Field(
        ..., description="Distinct non-null state values in colleges table"
    )
    total_colleges: StrictInt
    total_cutoff_cells: StrictInt
    calibration_status: StrictStr
    known_limitations: list[StrictStr]
