/** API types — mirror backend Pydantic schemas (Phase 4). */

export type Category =
  | "UR"
  | "OBC"
  | "EWS"
  | "SC"
  | "ST"
  | "UR-PwD"
  | "OBC-PwD"
  | "SC-PwD"
  | "ST-PwD"
  | "EWS-PwD";

export type QuotaPreference = "AIQ" | "state" | "both";

export type TargetRound = "R1" | "R2" | "mopup";

export type CalibrationStatus =
  | "calibrated"
  | "uncalibrated_directional_only"
  | "insufficient_data";

export interface PredictRankRequest {
  score: number;
  category: Category;
  year: number;
}

export interface PredictRankResponse {
  predicted_rank: number;
  predicted_percentile: number;
  predicted_percentile_low: number;
  predicted_percentile_high: number;
  confidence_interval_pp: number;
  year_disruption_flag: boolean;
  data_note: string;
}

export interface PredictCollegesRequest {
  rank: number;
  category: Category;
  domicile_state: string;
  quota_preference: QuotaPreference;
  target_round: TargetRound;
  year: number;
}

export interface CollegeAdmissionResult {
  college_id: number;
  college_name: string;
  course: string;
  category: string;
  quota_type: string;
  round: string;
  target_year: number;
  point_estimate_percentile: number;
  p_admit_raw: number | null;
  p_admit_calibrated: number | null;
  confidence_band_low: number;
  confidence_band_high: number;
  low_confidence: boolean;
  calibration_status: CalibrationStatus;
  disruption_flag: boolean;
  category_band_width: number;
  college_state: string | null;
  matches_domicile: boolean;
}

export interface CollegeTiers {
  safe: CollegeAdmissionResult[];
  moderate: CollegeAdmissionResult[];
  reach: CollegeAdmissionResult[];
  low_confidence: CollegeAdmissionResult[];
}

export interface PredictCollegesMetadata {
  target_year?: number;
  model_train_years?: number[];
  data_years_available?: number[];
  extrapolated?: boolean;
  note?: string | null;
  candidate_percentile?: number;
  domicile_state?: string;
  domicile_state_normalized?: string | null;
  domicile_filter_applied?: boolean;
  domicile_filter_note?: string;
  domicile_matches_in_response?: number;
  quota_preference?: string;
  state_quota_warning?: string;
}

export interface PredictCollegesResponse {
  tiers: CollegeTiers;
  metadata: PredictCollegesMetadata;
}

export interface CollegeHistoryRow {
  year: number;
  round: string;
  category: string;
  quota_type: string;
  closing_rank: number | null;
  normalized_percentile: number | null;
  disruption_flag: boolean;
}

export interface CollegeHistoryResponse {
  college_id: number;
  college_name: string;
  history: CollegeHistoryRow[];
}

export interface DataCoverageResponse {
  years_available: number[];
  states_covered: string[];
  states_covered_count: number;
  total_colleges: number;
  total_cutoff_cells: number;
  calibration_status: string;
  known_limitations: string[];
}

export interface ApiValidationError {
  detail: string | { loc: (string | number)[]; msg: string; type: string }[];
}

export type TierLabel = "Safe" | "Moderate" | "Reach";

export const CATEGORIES: { value: Category; label: string }[] = [
  { value: "UR", label: "UR (General)" },
  { value: "OBC", label: "OBC" },
  { value: "EWS", label: "EWS" },
  { value: "SC", label: "SC" },
  { value: "ST", label: "ST" },
  { value: "UR-PwD", label: "UR-PwD" },
  { value: "OBC-PwD", label: "OBC-PwD" },
  { value: "SC-PwD", label: "SC-PwD" },
  { value: "ST-PwD", label: "ST-PwD" },
  { value: "EWS-PwD", label: "EWS-PwD" },
];

export const QUOTA_OPTIONS: { value: QuotaPreference; label: string }[] = [
  { value: "AIQ", label: "All-India seats (15%)" },
  { value: "state", label: "State seats (coming soon)" },
  { value: "both", label: "Both (coming soon)" },
];

export const ROUND_OPTIONS: { value: TargetRound; label: string }[] = [
  { value: "R1", label: "Round 1" },
  { value: "R2", label: "Round 2" },
  { value: "mopup", label: "Mop-up" },
];

export const YEAR_OPTIONS = [2026, 2024, 2023, 2022, 2021] as const;

/** Accuracy checks for About page (student-friendly). */
export const ACCURACY_CHECKS = [
  {
    check: "2023 test",
    meaning: "Predicted 2023 cutoffs using 2021–2022 records",
    error: "About 1.1 points off on average",
  },
  {
    check: "2024 test",
    meaning: "Predicted 2024 cutoffs using 2021–2023 records",
    error: "About 1.3 points off on average",
  },
] as const;

export const DATA_SOURCES = [
  {
    name: "MCC All-India counselling archives",
    url: "https://mcc.nic.in/",
    note: "Round 1 seat records from 2021–2024",
  },
  {
    name: "NEET 2021 official results (NTA)",
    url: "https://nta.ac.in/Download/Notice/Notice_20211101224556.pdf",
  },
  {
    name: "NEET 2022 official results (NTA)",
    url: "https://nta.ac.in/Download/Notice/Notice_20220908133302.pdf",
  },
  {
    name: "NEET 2023 official results (NTA)",
    url: "https://cdnbbsr.s3waas.gov.in/s37bc1ec1d9c3426357e69acd5bf320061/uploads/2023/06/2023061375.pdf",
  },
  {
    name: "NEET 2024 re-revised results (NTA)",
    url: "https://exams.ntaonline.in/NEET/images/press-release-for-the-re-revised-result-declaration-of-the-neet-ug-2024-revised-as-on-26-july-2024.pdf",
  },
] as const;
