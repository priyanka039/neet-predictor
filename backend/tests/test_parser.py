"""Unit tests for the normalization + cutoff-derivation logic.

These run without network access or a real PDF: they exercise the column-mapping,
category basis (allotted vs candidate), and aggregation logic on synthetic rows.

Run from backend/:  python -m pytest tests/ -q
"""
from __future__ import annotations

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from pipeline.db import init_db, get_connection  # noqa: E402
from pipeline.load import canonical_category, load_allotments  # noqa: E402
from pipeline.scrapers.base import AllotmentRow  # noqa: E402
from pipeline.textutil import (  # noqa: E402
    normalize_category,
    normalize_college_name,
    normalize_name,
)


def _row(rank, college, cat, cand_cat, course="MBBS"):
    return AllotmentRow(
        rank=rank, quota_type="AIQ", raw_college_name=college, course=course,
        allotted_category=cat, candidate_category=cand_cat, year=2025, round="R1",
        counselling_body="MCC", source_url="http://example/test.pdf",
        scrape_date="2026-01-01T00:00:00",
    )


def test_category_normalization():
    assert normalize_category("General")[0] == "UR"
    assert normalize_category("OBC-NCL")[0] == "OBC"
    assert normalize_category("SC PwD") == ("SC", True)
    assert canonical_category("Open") == "UR"
    assert canonical_category("ST PwD") == "ST-PwD"


def test_name_normalization_dedup():
    a = normalize_name("Maulana Azad Medical College, New Delhi")
    b = normalize_name("MAULANA AZAD MEDICAL COLLEGE  NEW DELHI")
    assert a == b


# Real MCC institute strings from the 2024 R1 data (Step 1 sample) -> expected key.
# These verify: address/pincode stripping, abbreviation standardization, keeping the
# city, dropping duplicated address lines, and parenthetical removal.
COLLEGE_NAME_CASES = [
    (
        "AIIMS, New Delhi,AIIMS ANSARI NAGAR EAST AUROBINDO MARG NEW DELHI "
        "110029, Delhi (NCT), 110029",
        "aiims new delhi",
    ),
    (
        "Maulana Azad Medical College, New Delhi,2 Bahadur Shah Zafar Marg "
        "New Delhi, Delhi (NCT), 110002",
        "maulana azad medical college new delhi",
    ),
    (
        "JIPMER PUDUCHERRY,Dhanvantari Nagar Gorimedu Puducherry, Puducherry, 605006",
        "jipmer puducherry",
    ),
    (
        "SETH G.S. MEDICAL COLLEGE, MUMBAI,ACHARYA DONDE MARG PAREL MUMBAI, "
        "Maharashtra, 400012",
        "seth g s medical college mumbai",
    ),
    (
        "GOVERNMENT MEDICAL COLLEGE, BUNDI,GOVT MEDICAL COLLEGE BUNDI, "
        "Rajasthan, 323001",
        "government medical college bundi",
    ),
    (
        "GOVT. MEDICAL COLLEGE,AURANGABAD,Government Medical College, Aurangabad, "
        "Jubli Park, Panchakki Road, Aurangabad (M.S.)., Maharashtra, 431001",
        "government medical college aurangabad",
    ),
    (
        # The cap stops at the city ("mumbai"); the noisy address tail
        # ("Sir JJ Group ... Byculla") is discarded. Repeated "j" (J.J.) collapses.
        "GRANT MEDICAL COLL & SIR J.J.HOSP,MUMBAI,Sir JJ Group of HospitalCompound, "
        "Sir JJ Road, Byculla Mumbai, Maharashtra, 400008",
        "grant medical college sir j hospital mumbai",
    ),
    (
        "DR.S.N. MEDICAL COLLEGE, JODHPUR,RESIDENCY ROAD SHASTRI NAGAR JODHPUR "
        "RAJASTHAN 342 003, Rajasthan, 342003",
        "doctor s n medical college jodhpur",
    ),
    (
        "GANDHI MEDICAL COLLEGE, BHOPAL,Royal Market Sultania Road Bhopal, "
        "Madhya Pradesh, 462001",
        "gandhi medical college bhopal",
    ),
    (
        "STANLEY MEDICAL COLLEGE, CHENNAI,No.1, Old Jail Road Chennai, "
        "Tamil Nadu, 600001",
        "stanley medical college chennai",
    ),
    (
        "GOVT.MEDICAL COLLEGE, THRISSUR,Govt.Medical College,Thrissur,Medical "
        "College P.O, Pin -680596, Thrissur District., Kerala, 680596",
        "government medical college thrissur",
    ),
    (
        "Govt Medical College Ratlam,Gram Banjali, Sailana Road, NH927A, "
        "Madhya Pradesh 457001, India, Madhya Pradesh, 457001",
        "government medical college ratlam",
    ),
]


def test_normalize_college_name_patterns():
    for raw, expected in COLLEGE_NAME_CASES:
        assert normalize_college_name(raw) == expected, raw


def test_normalize_college_name_keeps_city_distinct():
    # Same name, different city must NOT merge.
    a = normalize_college_name("Govt Medical College, Nagpur, Maharashtra, 440018")
    b = normalize_college_name("Govt Medical College, Aurangabad, Maharashtra, 431001")
    assert a != b
    assert a == "government medical college nagpur"


def test_normalize_college_name_merges_format_variants():
    # Same institution, different address formatting / abbreviation -> same key.
    v1 = normalize_college_name(
        "GOVT. MEDICAL COLLEGE, SURAT,New Civil Hospital Campus, Gujarat, 395001"
    )
    v2 = normalize_college_name(
        "Government Medical College, Surat, Majura Gate, Surat - 395001, Gujarat"
    )
    assert v1 == v2 == "government medical college surat"


def test_dental_not_merged_with_medical():
    # Regression: a "(DENTAL)" college must NOT collapse into the medical college
    # of the same name + city (the parenthetical is meaningful, not noise).
    medical = normalize_college_name(
        "S.C.B. MEDICAL COLLEGE, CUTTACK,Mangalabag, Cuttack, Odisha, 753007"
    )
    dental = normalize_college_name(
        "S.C.B. MEDICAL COLL(DENTAL),CUTTACK,S.C.B. Dental College and Hospital, "
        "Mangalabag, Cuttack, Odisha, 753007"
    )
    assert medical != dental
    assert "dental" in dental


def test_distinct_campuses_not_merged():
    # Regression: two campuses of the same deemed university in different cities
    # must stay distinct (city is the 3rd segment after the university name).
    manipal = normalize_college_name(
        "Kasturba Medical College, Manipal Univ., Manipal,Madhav Nagar, Manipal, "
        "Karnataka, 576104"
    )
    mangalore = normalize_college_name(
        "Kasturba Medical College, Manipal Univ., Mangalore,Light house Hill Road, "
        "Mangalore, Karnataka, 575001"
    )
    assert manipal != mangalore
    assert manipal == "kasturba medical college manipal university"
    assert mangalore == "kasturba medical college manipal university mangalore"


def test_fragmentation_cases_merge_across_years():
    # Real 2023-vs-2024 raw strings that previously fragmented into two college_ids
    # because address localities leaked into the key. They must now produce one key.
    pairs = [
        (
            "JIPMER KARAIKAL,JIPMER Academic Campus, FCI Link Road, Kovilpathu, "
            "Karaikal - 609602, Puducherry, 609602",
            "JIPMER KARAIKAL,Dhanvantari Nagar Gorimedu Puducherry 605006, "
            "Puducherry, 605006",
        ),
        (
            "Government Medical College Satna ,Near Kendriya Vidyalaya No. 2, "
            "Kripalpur Satna, Madhya Pradesh, 485001",
            "Government Medical College Satna ,Satna, Madhya Pradesh, 485001",
        ),
        (
            "AIIMS Jammu,AIIMS, Vijaypur, Jammu, Jammu and Kashmir, "
            "Jammu And Kashmir, 184120",
            "AIIMS Jammu,AIIMS Vijaypur Samba Jammu, Jammu And Kashmir, 184101",
        ),
        (
            "ESIC Medical College & Hospital, Bihta,ESIC Medical College and "
            "Hospital, Bihta, Bihar, 801103",
            "ESIC Medical College & Hospital, Bihta,ESIC Medical College and "
            "Hospital Bihta Patna, Bihar, 801103",
        ),
        (
            "SRM Medical College and Hospital, Chennai,SRM MEDICAL COLLEGE HOSPITAL "
            "AND RESEARCH CENTRE, Potheri, Tamil Nadu, 603203",
            "SRM Medical College and Hospital, Chennai,SRM NAGAR, POTHERI, "
            "KATTANKULATHUR - 603203, Tamil Nadu, 603203",
        ),
    ]
    for a, b in pairs:
        assert normalize_college_name(a) == normalize_college_name(b), (a, b)


def test_cutoff_uses_allotted_not_candidate_category(tmp_path):
    db = tmp_path / "t.db"
    init_db(db)
    conn = get_connection(db)
    try:
        # Two candidates at the same college/course. One is an OBC candidate who
        # was allotted a UR (General) seat on merit. Cutoffs must bucket by the
        # ALLOTTED category, so both belong to UR here.
        rows = [
            _row(100, "Test Medical College", "UR", "OBC"),
            _row(250, "Test Medical College", "UR", "UR"),
            _row(900, "Test Medical College", "OBC", "OBC"),
        ]
        review = tmp_path / "review.csv"
        result = load_allotments(conn, rows, review)
        assert result.rows_valid == 3
        assert result.rows_flagged == 0

        ur = conn.execute(
            "SELECT opening_rank, closing_rank, total_seats_category FROM cutoffs "
            "WHERE category='UR' AND course='MBBS'"
        ).fetchone()
        assert (ur["opening_rank"], ur["closing_rank"], ur["total_seats_category"]) == (100, 250, 2)

        obc = conn.execute(
            "SELECT opening_rank, closing_rank, total_seats_category FROM cutoffs "
            "WHERE category='OBC' AND course='MBBS'"
        ).fetchone()
        assert (obc["opening_rank"], obc["closing_rank"], obc["total_seats_category"]) == (900, 900, 1)
    finally:
        conn.close()


def test_flagging_missing_critical_fields(tmp_path):
    db = tmp_path / "t.db"
    init_db(db)
    conn = get_connection(db)
    try:
        rows = [
            _row(None, "Some College", "UR", "UR"),   # missing rank
            _row(123, "", "UR", "UR"),                  # missing college
            _row(124, "Good College", "UR", "UR"),      # valid
        ]
        review = tmp_path / "review.csv"
        result = load_allotments(conn, rows, review)
        assert result.rows_valid == 1
        assert result.rows_flagged == 2
        assert review.exists()
    finally:
        conn.close()
