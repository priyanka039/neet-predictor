"""Verified NTA NEET-UG statistics for Phase 2.

ONLY primary NTA / government-hosted press releases. Each record cites source_url.
Figures are presented for human review before load_nta_stats.py inserts them.

2024 uses the *re-revised* result (26 July 2024, post-SC order), NOT the 4 June
provisional release (which counted 2,333,297 appeared incl. 135 UFM cases).
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class YearTotals:
    year: int
    total_registered: int
    total_appeared: int
    total_qualified: int
    source_url: str
    notes: str = ""


@dataclass(frozen=True)
class CategoryTotals:
    year: int
    category: str  # NTA bucket name stored in qualifiers.category
    total_appeared: int | None
    total_qualified: int
    cutoff_percentile: float | None  # NTA qualifying criteria (50, 40, 45)
    cutoff_score: int | None  # lower bound of qualifying marks range (revised year)
    source_url: str


# --- PRIMARY SOURCES ---
SRC_2021 = "https://nta.ac.in/Download/Notice/Notice_20211101224556.pdf"
# NTA press release 1 November 2021 (result declaration). Tables 1, 3(a), 5.

SRC_2022 = "https://nta.ac.in/Download/Notice/Notice_20220908133302.pdf"
# NTA press release 7 September 2022 (result declaration). Tables 1, 4, 7.

SRC_2023 = (
    "https://cdnbbsr.s3waas.gov.in/s37bc1ec1d9c3426357e69acd5bf320061/"
    "uploads/2023/06/2023061375.pdf"
)
# NTA press release 13 June 2023 (Result declaration). Government CDN mirror of
# the official release; tables 3-7 in the PDF.

SRC_2024_REVISED = (
    "https://exams.ntaonline.in/NEET/images/"
    "press-release-for-the-re-revised-result-declaration-of-the-neet-ug-2024-"
    "revised-as-on-26-july-2024.pdf"
)
# NTA press release 26 July 2024 (re-revised result per SC order W.P.(C) 335/2024).
# Appeared = 2,333,162 excludes 135 UFM cases (note in PDF footer).

YEAR_TOTALS: list[YearTotals] = [
    YearTotals(
        year=2021,
        total_registered=1_614_777,
        total_appeared=1_544_275,
        total_qualified=870_074,
        source_url=SRC_2021,
        notes="NTA press release 1 Nov 2021, Table 1 totals row.",
    ),
    YearTotals(
        year=2022,
        total_registered=1_872_343,
        total_appeared=1_764_571,
        total_qualified=993_069,
        source_url=SRC_2022,
        notes="NTA press release 7 Sep 2022, Table 1 totals row.",
    ),
    YearTotals(
        year=2023,
        total_registered=2_087_462,
        total_appeared=2_038_596,
        total_qualified=1_145_976,
        source_url=SRC_2023,
        notes="NTA press release 13 Jun 2023, Table totals row.",
    ),
    YearTotals(
        year=2024,
        total_registered=2_406_079,
        total_appeared=2_333_162,
        total_qualified=1_315_853,
        source_url=SRC_2024_REVISED,
        notes="NTA re-revised press release 26 Jul 2024 (excl. 135 UFM).",
    ),
]

# Category appeared/qualified from the same press-release tables (2023: table 4;
# 2024 re-revised: table 4). PwD rows from table 7 (qualified counts only;
# appeared not broken out separately in the PDF — left NULL for PwD buckets).
CATEGORY_TOTALS: list[CategoryTotals] = [
    # ---- 2021 ----
    CategoryTotals(2021, "OBC", 667_389, 396_772, 40.0, 137, SRC_2021),
    CategoryTotals(2021, "SC", 223_883, 114_221, 40.0, 137, SRC_2021),
    CategoryTotals(2021, "ST", 93_789, 40_193, 40.0, 137, SRC_2021),
    CategoryTotals(2021, "General", 438_242, 239_789, 50.0, 138, SRC_2021),
    CategoryTotals(2021, "EWS", 120_972, 79_099, 50.0, 138, SRC_2021),
    CategoryTotals(2021, "UR/EWS-PH", None, 313, 45.0, 137, SRC_2021),
    CategoryTotals(2021, "OBC-PH", None, 157, 40.0, 121, SRC_2021),
    CategoryTotals(2021, "SC-PH", None, 59, 40.0, 121, SRC_2021),
    CategoryTotals(2021, "ST-PH", None, 14, 40.0, 121, SRC_2021),
    # ---- 2022 ----
    CategoryTotals(2022, "OBC", 750_871, 447_753, 40.0, 116, SRC_2022),
    CategoryTotals(2022, "SC", 252_054, 131_767, 40.0, 116, SRC_2022),
    CategoryTotals(2022, "ST", 103_397, 47_295, 40.0, 116, SRC_2022),
    CategoryTotals(2022, "General", 529_929, 282_184, 50.0, 117, SRC_2022),
    CategoryTotals(2022, "EWS", 128_320, 84_070, 50.0, 117, SRC_2022),
    CategoryTotals(2022, "UR/EWS-PH", None, 328, 45.0, 116, SRC_2022),
    CategoryTotals(2022, "OBC-PH", None, 160, 40.0, 104, SRC_2022),
    CategoryTotals(2022, "SC-PH", None, 56, 40.0, 104, SRC_2022),
    CategoryTotals(2022, "ST-PH", None, 13, 40.0, 104, SRC_2022),
    # ---- 2023 ----
    CategoryTotals(2023, "OBC", 873_173, 525_194, 40.0, 136, SRC_2023),
    CategoryTotals(2023, "SC", 294_995, 153_674, 40.0, 136, SRC_2023),
    CategoryTotals(2023, "ST", 126_121, 56_381, 40.0, 136, SRC_2023),
    CategoryTotals(2023, "General", 592_110, 312_405, 50.0, 137, SRC_2023),
    CategoryTotals(2023, "EWS", 152_197, 98_322, 50.0, 137, SRC_2023),
    CategoryTotals(2023, "UR/EWS-PH", None, 405, 45.0, 136, SRC_2023),
    CategoryTotals(2023, "OBC-PH", None, 179, 40.0, 120, SRC_2023),
    CategoryTotals(2023, "SC-PH", None, 50, 40.0, 120, SRC_2023),
    CategoryTotals(2023, "ST-PH", None, 23, 40.0, 120, SRC_2023),
    # ---- 2024 re-revised ----
    CategoryTotals(2024, "OBC", 1_026_321, 618_525, 40.0, 163, SRC_2024_REVISED),
    CategoryTotals(2024, "SC", 344_309, 178_741, 40.0, 163, SRC_2024_REVISED),
    CategoryTotals(2024, "ST", 150_178, 68_501, 40.0, 163, SRC_2024_REVISED),
    CategoryTotals(2024, "General", 625_446, 333_929, 50.0, 162, SRC_2024_REVISED),
    CategoryTotals(2024, "EWS", 186_908, 116_157, 50.0, 162, SRC_2024_REVISED),
    CategoryTotals(2024, "UR/EWS-PH", None, 473, 45.0, 161, SRC_2024_REVISED),
    CategoryTotals(2024, "OBC-PH", None, 269, 40.0, 143, SRC_2024_REVISED),
    CategoryTotals(2024, "SC-PH", None, 54, 40.0, 143, SRC_2024_REVISED),
    CategoryTotals(2024, "ST-PH", None, 13, 40.0, 142, SRC_2024_REVISED),
]

# PwD appeared: NTA table 5 aggregates all PwBD in one row (not per vertical),
# so per-category appeared is NULL; category_percentile uses qualified pool only.
