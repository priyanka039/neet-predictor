"""Unit tests for state extraction from MCC college addresses."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pipeline.textutil import extract_state_from_college_name, normalize_state_name  # noqa: E402


def test_extract_state_maharashtra():
    raw = (
        "SETH G.S. MEDICAL COLLEGE, MUMBAI,ACHARYA DONDE MARG PAREL MUMBAI, "
        "Maharashtra, 400012"
    )
    assert extract_state_from_college_name(raw) == "Maharashtra"


def test_extract_state_delhi_nct():
    raw = (
        "AIIMS, New Delhi,AIIMS ANSARI NAGAR EAST AUROBINDO MARG NEW DELHI 110029, "
        "Delhi (NCT), 110029"
    )
    assert extract_state_from_college_name(raw) == "Delhi"


def test_extract_state_unknown_returns_none():
    assert extract_state_from_college_name("Some College Without Address") is None


def test_normalize_domicile_state():
    assert normalize_state_name("delhi") == "Delhi"
    assert normalize_state_name("Delhi (NCT)") == "Delhi"
