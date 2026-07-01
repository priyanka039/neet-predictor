"""Shared text-normalization helpers for college names and category codes.

Normalization is deliberately aggressive (used as a dedup key), but the raw value
is always preserved elsewhere so nothing is lost.
"""
from __future__ import annotations

import re

# Common category spellings -> canonical code.
_CATEGORY_MAP = {
    "OPEN": "UR",
    "GENERAL": "UR",
    "GEN": "UR",
    "UR": "UR",
    "EWS": "EWS",
    "GEN-EWS": "EWS",
    "OBC": "OBC",
    "OBC-NCL": "OBC",
    "BC": "OBC",
    "SC": "SC",
    "ST": "ST",
}

_PWD_TOKENS = ("PWD", "PH", "PWBD")


def normalize_name(name: str) -> str:
    """Aggressively normalize an institution name into a dedup key.

    Lowercases, strips punctuation, collapses whitespace, and removes a few
    extremely common filler tokens. Intentionally lossy; never stored as the
    display name.

    NOTE: This is the *legacy* normalizer (keeps the whole address). For college
    identity use `normalize_college_name`, which strips the volatile postal
    address so the same institution merges across years.
    """
    if not name:
        return ""
    s = name.strip().lower()
    s = s.replace("&", " and ")
    s = re.sub(r"[^a-z0-9]+", " ", s)
    tokens = [t for t in s.split() if t]
    # Drop a few ubiquitous filler words that add no disambiguating value.
    filler = {"the", "of", "for", "and"}
    tokens = [t for t in tokens if t not in filler]
    return " ".join(tokens)


# Indian states + UTs (lowercased). Used to strip the trailing "<State>" that
# MCC appends to every institute address. City names are NOT in this set, so they
# survive (city legitimately disambiguates same-named colleges).
_STATE_UT_NAMES = {
    "andhra pradesh", "arunachal pradesh", "assam", "bihar", "chhattisgarh",
    "chattisgarh", "goa", "gujarat", "haryana", "himachal pradesh", "jharkhand",
    "karnataka", "kerala", "madhya pradesh", "maharashtra", "manipur", "meghalaya",
    "mizoram", "nagaland", "odisha", "orissa", "punjab", "rajasthan", "sikkim",
    "tamil nadu", "tamilnadu", "telangana", "tripura", "uttar pradesh",
    "uttarakhand", "uttaranchal", "west bengal", "andaman and nicobar islands",
    "andaman and nicobar", "chandigarh", "dadra and nagar haveli", "daman and diu",
    "delhi", "nct of delhi", "jammu and kashmir", "ladakh", "lakshadweep",
    "puducherry", "pondicherry", "india",
}

# Canonical display names for API / domicile matching (keys are normalized lowercase).
_STATE_DISPLAY: dict[str, str] = {
    "andhra pradesh": "Andhra Pradesh",
    "arunachal pradesh": "Arunachal Pradesh",
    "assam": "Assam",
    "bihar": "Bihar",
    "chhattisgarh": "Chhattisgarh",
    "chattisgarh": "Chhattisgarh",
    "goa": "Goa",
    "gujarat": "Gujarat",
    "haryana": "Haryana",
    "himachal pradesh": "Himachal Pradesh",
    "jharkhand": "Jharkhand",
    "karnataka": "Karnataka",
    "kerala": "Kerala",
    "madhya pradesh": "Madhya Pradesh",
    "maharashtra": "Maharashtra",
    "manipur": "Manipur",
    "meghalaya": "Meghalaya",
    "mizoram": "Mizoram",
    "nagaland": "Nagaland",
    "odisha": "Odisha",
    "orissa": "Odisha",
    "punjab": "Punjab",
    "rajasthan": "Rajasthan",
    "sikkim": "Sikkim",
    "tamil nadu": "Tamil Nadu",
    "tamilnadu": "Tamil Nadu",
    "telangana": "Telangana",
    "tripura": "Tripura",
    "uttar pradesh": "Uttar Pradesh",
    "uttarakhand": "Uttarakhand",
    "uttaranchal": "Uttarakhand",
    "west bengal": "West Bengal",
    "andaman and nicobar islands": "Andaman and Nicobar Islands",
    "andaman and nicobar": "Andaman and Nicobar Islands",
    "chandigarh": "Chandigarh",
    "dadra and nagar haveli": "Dadra and Nagar Haveli and Daman and Diu",
    "daman and diu": "Dadra and Nagar Haveli and Daman and Diu",
    "delhi": "Delhi",
    "nct of delhi": "Delhi",
    "jammu and kashmir": "Jammu and Kashmir",
    "ladakh": "Ladakh",
    "lakshadweep": "Lakshadweep",
    "puducherry": "Puducherry",
    "pondicherry": "Puducherry",
}

# Tokens that mark a comma-segment as street-level address noise (below city).
# If a segment contains any of these words, the whole segment is dropped.
_STREET_TOKENS = {
    "road", "rd", "marg", "nagar", "sector", "lane", "street", "opp", "near",
    "campus", "building", "bldg", "phase", "block", "plot", "colony", "chowk",
    "pura", "dist", "distt", "district", "highway", "nh", "bypass", "town",
    "village", "gram", "garden", "park", "market", "gate", "complex", "floor",
    "post", "po", "tehsil", "taluka", "taluk", "pin", "cross", "ward", "mandi",
    "bazar", "bazaar", "society", "layout", "extn", "annexe", "annex", "enclave",
    "vihar", "no", "office", "principal", "director", "behind", "beside", "via",
    "stop", "station", "circle", "crossing", "compound", "premises",
    "admission", "cell", "academic", "section",  # administrative-block noise
}

# Filler words that never help identify a college; dropped after tokenizing.
_NAME_FILLER = {"the", "of", "for", "and", "at", "in", "on", "a", "nct"}

# Words that mark a comma-segment as a NAME continuation (not the city), e.g.
# "Kasturba Medical College, Manipal Univ., Manipal" -- "Manipal Univ." is part of
# the name, the city is the next segment. Keeps multi-part institution names intact.
_INSTITUTION_WORDS = {
    "university", "univ", "universities", "institute", "inst", "institutes",
    "college", "coll", "colls", "hospital", "hosp", "medical", "med",
    "sciences", "science", "sci", "dental", "school", "academy", "faculty",
    "research", "centre", "center", "esic",
}

# States/UTs that should STOP segment scanning when met (i.e. treated as address).
# Excludes the four UT names that are ALSO city names (Delhi, Puducherry/Pondicherry,
# Chandigarh) so a college whose city == UT name keeps its city instead of going bare.
_STOP_STATES = _STATE_UT_NAMES - {
    "delhi", "nct of delhi", "puducherry", "pondicherry", "chandigarh",
}

# Abbreviation variants -> canonical token (whole-token replacement).
_ABBREV = {
    "govt": "government", "gov": "government", "govts": "government",
    "inst": "institute", "instt": "institute", "instn": "institute",
    "instns": "institute", "institutes": "institute",
    "coll": "college", "colls": "college", "clg": "college",
    "med": "medical", "medicine": "medical",
    "sci": "science", "scis": "science", "sciences": "science",
    "hosp": "hospital", "hospt": "hospital", "hsopt": "hospital",
    "hosptl": "hospital", "hosps": "hospital", "hospitals": "hospital",
    "univ": "university", "univs": "university", "universities": "university",
    "dr": "doctor", "drs": "doctor",
    "dept": "department", "deptt": "department",
    "edu": "education", "edn": "education",
    "res": "research",
}


# Manual canonical-key overrides for the handful of colleges the structural
# normalizer cannot unify safely on its own. Each maps a normalizer OUTPUT key to
# the canonical key it should collapse into. We use this (instead of widening the
# heuristics) because the ambiguity here is area-vs-city, and a broad rule risks
# OVER-merging genuinely distinct colleges (silent corruption), which is worse.
# Keep this list tiny, explicit, and commented.
_MANUAL_KEY_OVERRIDES = {
    # Osmania Medical College: one year's raw repeats the locality ("Koti") so the
    # city "Hyderabad" is dropped; the other year keeps "Koti Hyderabad". Same college.
    "osmania medical college koti hyderabad": "osmania medical college koti",
    # ESIC Dental College & Hospital, Rohini (Delhi): one MCC spelling bakes "Rohini"
    # into the name segment, the other only has it in the (dropped) address. Same college.
    "esic dental college hospital rohini": "esic dental college hospital",
}


def _is_pincode(seg: str) -> bool:
    """True if a segment is just a postal pincode (handles spaced '342 003')."""
    digits = seg.replace(" ", "").replace("-", "")
    return bool(re.fullmatch(r"\d{5,6}", digits))


# Words that mark a parenthetical as noise (drop it). Otherwise the parenthetical
# content is KEPT (e.g. "(DENTAL)" distinguishes a dental from a medical college).
_PAREN_NOISE_WORDS = {
    "female", "male", "seat", "only", "estd", "established", "defunct", "closed",
    "new", "regular", "self", "financing", "nct", "dt", "po",
}


def _strip_noise_parentheses(s: str) -> str:
    """Remove parentheticals that are address/quota noise; keep meaningful ones.

    Noise = very short content (<=3 chars after compacting, e.g. "(M.S.)", "(U.P.)",
    "(P.O)") or content containing a known noise word ("(Female Seat only)").
    Meaningful content (e.g. "(DENTAL)") is unwrapped and kept.
    """
    def repl(m: re.Match[str]) -> str:
        inner = m.group(1)
        compact = re.sub(r"[^a-z0-9]", "", inner.lower())
        words = set(re.findall(r"[a-z]+", inner.lower()))
        if len(compact) <= 3 or (words & _PAREN_NOISE_WORDS):
            return " "
        return f" {inner} "

    return re.sub(r"\(([^)]*)\)", repl, s)


def _is_address_segment(seg: str) -> bool:
    """Heuristic: True if a comma-segment is street-level address noise (below city).

    Address markers: any digit, a known street token, a bare state name, or 3+ words
    (free-text postal lines are long; official city names are 1-2 words).
    """
    if re.search(r"\d", seg):
        return True
    if seg in _STOP_STATES:
        return True
    words = set(re.findall(r"[a-z]+", seg))
    if not words:
        return True
    if words & _STREET_TOKENS:
        return True
    if len(words) >= 4:  # free-text postal lines are long; city names are <=3 words
        return True
    return False


def normalize_college_name(raw: str) -> str:
    """Normalize an MCC institute string into a stable cross-year identity key.

    The MCC institute field looks like:
        "<Name>, <City>,<free-text street address>, <State>, <pincode>"
    The name+city prefix is stable across years (MCC master list); the postal
    address is volatile. This function keeps name + city and discards the address.

    Steps: drop parentheticals -> split on commas -> drop trailing state/pincode
    segments -> drop street-level segments (those with digits or street tokens or
    that are a bare state name) -> standardize abbreviations -> drop filler ->
    de-duplicate repeated tokens (handles address lines that repeat the name).

    The raw string is never modified or lost; this only computes the match key.
    """
    if not raw:
        return ""

    s = raw.lower().replace("&", " and ")
    s = _strip_noise_parentheses(s)

    segments = [seg.strip() for seg in s.split(",")]

    # Drop trailing pincode / state / empty segments (the address tail).
    while segments and (
        segments[-1] == ""
        or _is_pincode(segments[-1])
        or segments[-1] in _STATE_UT_NAMES
    ):
        segments.pop()

    # Build the identity from: the core name (segment 0) + any NAME-continuation
    # segments (those carrying institution words like "Univ"/"College") + the first
    # real CITY segment, then stop. Everything after the city is street-level address
    # (volatile year-to-year) and is discarded. This simultaneously:
    #   * merges a college across years even when its address formatting changes, and
    #   * keeps distinct institutions apart (different city, or "(DENTAL)" in the name,
    #     or a campus city sitting in the 3rd segment after a "..., Univ., City" name).
    kept: list[str] = []
    city_done = False
    for seg in segments:
        if seg == "":
            continue
        if not kept:
            kept.append(seg)  # core name (first non-empty segment)
            continue
        if city_done:
            break
        if _is_address_segment(seg):
            break
        words = set(re.findall(r"[a-z]+", seg))
        if words & _INSTITUTION_WORDS:
            kept.append(seg)  # name continuation -- keep scanning for the city
            continue
        kept.append(seg)  # the city
        city_done = True

    if not kept:
        return ""

    # Core name (segment 0) keeps single-letter initials (e.g. "S.C.B.", "G.S.").
    # Later segments are address/city: drop stray single-char tokens there (e.g. the
    # "p o" left by "Medical College P.O") which would otherwise destabilize the key.
    core_tokens = re.findall(r"[a-z0-9]+", kept[0])
    rest_tokens = [t for t in re.findall(r"[a-z0-9]+", " ".join(kept[1:])) if len(t) > 1]
    tokens = core_tokens + rest_tokens

    tokens = [t for t in tokens if not re.fullmatch(r"\d{3,}", t)]  # stray pincodes
    tokens = [_ABBREV.get(t, t) for t in tokens]
    tokens = [t for t in tokens if t not in _NAME_FILLER and t not in _STREET_TOKENS]

    # De-duplicate repeated tokens, preserving order (collapses address lines that
    # echo the institution name, e.g. "... BUNDI, GOVT MEDICAL COLLEGE BUNDI ...").
    seen: set[str] = set()
    out: list[str] = []
    for t in tokens:
        if t not in seen:
            seen.add(t)
            out.append(t)
    key = " ".join(out)
    return _MANUAL_KEY_OVERRIDES.get(key, key)


def _normalize_state_key(segment: str) -> str:
    """Lowercase state segment with parentheticals stripped for lookup."""
    s = segment.lower().strip()
    s = re.sub(r"\([^)]*\)", "", s).strip()
    s = re.sub(r"\s+", " ", s)
    return s


def extract_state_from_college_name(raw: str) -> str | None:
    """Extract Indian state/UT from MCC institute address tail, if present.

    MCC format: ``<Name>, <City>, <address...>, <State>, <pincode>``.
    Returns a canonical display name (e.g. ``Delhi``, ``Maharashtra``) or None
    when the trailing state cannot be identified reliably.
    """
    if not raw:
        return None

    segments = [seg.strip() for seg in raw.split(",")]
    while segments and (segments[-1] == "" or _is_pincode(segments[-1])):
        segments.pop()
    if not segments:
        return None

    tail_key = _normalize_state_key(segments[-1])
    if tail_key in _STATE_DISPLAY:
        return _STATE_DISPLAY[tail_key]

    # Handle combined tails like "delhi nct" after stripping parens.
    for state_key, display in sorted(
        _STATE_DISPLAY.items(), key=lambda kv: len(kv[0]), reverse=True,
    ):
        if tail_key == state_key or tail_key.endswith(f" {state_key}"):
            return display

    return None


def normalize_state_name(raw: str) -> str | None:
    """Normalize a user-supplied domicile state to canonical display form."""
    if not raw or not raw.strip():
        return None
    key = _normalize_state_key(raw)
    if key in _STATE_DISPLAY:
        return _STATE_DISPLAY[key]
    for state_key, display in sorted(
        _STATE_DISPLAY.items(), key=lambda kv: len(kv[0]), reverse=True,
    ):
        if key == state_key or key.endswith(state_key):
            return display
    return None


def normalize_category(raw: str) -> tuple[str, bool]:
    """Return (canonical_category_code, is_pwd).

    PwD is a horizontal reservation, so it is split out as a separate flag and the
    underlying vertical category (UR/EWS/OBC/SC/ST) is preserved.
    """
    if not raw:
        return ("", False)
    s = raw.strip().upper()
    s = s.replace(".", " ").replace("/", " ").replace("-", " ")
    s = re.sub(r"\s+", " ", s).strip()
    tokens = s.split(" ")

    is_pwd = any(tok in _PWD_TOKENS for tok in tokens)

    # Find the first token that maps to a vertical category.
    vertical = ""
    for tok in tokens:
        if tok in _CATEGORY_MAP:
            vertical = _CATEGORY_MAP[tok]
            break
    # Also handle joined forms like "OBCNCL" or "GENEWS".
    if not vertical:
        joined = s.replace(" ", "")
        for key, val in _CATEGORY_MAP.items():
            if key.replace("-", "") == joined:
                vertical = val
                break
    return (vertical, is_pwd)


def normalize_course(raw: str) -> str:
    """Normalize a course name to a short canonical token where possible."""
    if not raw:
        return ""
    s = raw.strip().upper()
    s = re.sub(r"[^A-Z]", "", s)
    if "MBBS" in s:
        return "MBBS"
    if "BDS" in s:
        return "BDS"
    if "BSC" in s or "NURSING" in s:
        return "BSc Nursing"
    return raw.strip()
