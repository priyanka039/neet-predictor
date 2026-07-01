"""MCC (Medical Counselling Committee) archive scraper.

Phase 1 proof-of-concept: AIQ Round 1, 2025 allotment result.

MCC publishes per-candidate allotment lists (rank, quota, institute, course,
allotted category, candidate category). We parse those rows; cutoffs are derived
downstream in load.py.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

from ..parsers.pdf_tables import detect_pdf_type, extract_table_rows
from .base import AbstractScraper, AllotmentRow, PoliteSession, SourceDocument

USER_AGENT = (
    "neet-predictor-research/0.1 (educational counselling-data project; "
    "contact: project maintainer)"
)
MCC_BASE = "https://mcc.nic.in"

# Pages most likely to link to UG allotment-result PDFs. The archive page is the
# comprehensive multi-year index; the counselling page carries the current cycle.
CANDIDATE_INDEX_PATHS = [
    "/",
    "/ug-medical-counselling/",
    "/archive-ug/",
]

# An anchor must look like a result/allotment file...
_RESULT_HINTS = ("result", "allot")
# ...and must NOT be one of these non-result documents.
_EXCLUDE_HINTS = (
    "notice", "schedule", "withdrawn", "resignation", "refund", "corrigendum",
    "vacancy position", "seat matrix", "registration", "instruction", "faq",
    "addendum", "extension", "guidelines",
)

# Round matchers use word boundaries so "round-i" does NOT match "round-ii".
_ROUND_PATTERNS = {
    "R1": re.compile(r"round[\s\-]*(?:0*1|i)\b", re.I),
    "R2": re.compile(r"round[\s\-]*(?:0*2|ii)\b", re.I),
    "R3": re.compile(r"round[\s\-]*(?:0*3|iii)\b", re.I),
}


def _round_pattern(round_code: str) -> re.Pattern[str]:
    rc = round_code.strip().upper()
    if rc in _ROUND_PATTERNS:
        return _ROUND_PATTERNS[rc]
    # Fall back to a literal match for anything else (e.g. STRAY, MOPUP).
    return re.compile(re.escape(rc), re.I)


# Header keyword -> AllotmentRow field. Order matters for ambiguous "category".
_HEADER_FIELDS = {
    "rank": "rank",
    "air": "rank",
    "quota": "quota_type",
    "institute": "raw_college_name",
    "college": "raw_college_name",
    "course": "course",
}


class MCCScraper(AbstractScraper):
    counselling_body = "MCC"

    def __init__(self, delay_seconds: float = 2.5, timeout: int = 60):
        self.session = PoliteSession(MCC_BASE, USER_AGENT, delay_seconds)
        self.timeout = timeout
        self._http = requests.Session()
        self._http.headers.update({"User-Agent": USER_AGENT})

    # ------------------------------------------------------------------ discover
    def discover(self, year: int, round: str) -> list[SourceDocument]:
        """Find result/allotment PDFs for a year + round.

        MCC hosts PDFs on an opaque S3 CDN, so the meaning lives entirely in the
        anchor *text* (e.g. "Final Result of Round 1 NEET UG 2024"). We match on
        that text, not the URL.
        """
        round_pat = _round_pattern(round)
        scored: list[tuple[int, SourceDocument]] = []
        seen_urls: set[str] = set()

        for path in CANDIDATE_INDEX_PATHS:
            index_url = urljoin(MCC_BASE + "/", path.lstrip("/"))
            if not self.session.can_fetch(index_url):
                continue
            self.session.wait()
            try:
                resp = self._http.get(index_url, timeout=self.timeout)
            except requests.RequestException:
                continue
            if resp.status_code != 200 or not resp.text:
                continue

            soup = BeautifulSoup(resp.text, "lxml")
            for a in soup.find_all("a", href=True):
                href = a["href"].strip()
                if not href.lower().endswith(".pdf"):
                    continue
                text = " ".join((a.get_text() or "").split())
                tl = text.lower()

                if str(year) not in text:
                    continue
                if not round_pat.search(text):
                    continue
                if not any(h in tl for h in _RESULT_HINTS):
                    continue
                if any(x in tl for x in _EXCLUDE_HINTS):
                    continue

                abs_url = urljoin(index_url, href)
                if abs_url in seen_urls:
                    continue
                seen_urls.add(abs_url)

                scored.append((
                    self._score_title(tl),
                    SourceDocument(
                        url=abs_url,
                        year=year,
                        round=round,
                        quota_type="AIQ",
                        counselling_body=self.counselling_body,
                        title=text,
                    ),
                ))

        scored.sort(key=lambda s: s[0], reverse=True)
        return [doc for _, doc in scored]

    @staticmethod
    def _score_title(title_lower: str) -> int:
        """Higher = more likely to be the authoritative per-candidate result file."""
        score = 0
        if "final" in title_lower:
            score += 3
        if "provisional" in title_lower:
            score += 1
        if "allot" in title_lower:
            score += 1
        if "revised" in title_lower:  # prefer the original over revised re-issues
            score -= 1
        return score

    # ------------------------------------------------------------------ download
    def download(self, doc: SourceDocument, dest_dir: Path) -> Path:
        if not self.session.can_fetch(doc.url):
            raise PermissionError(f"robots.txt disallows fetching: {doc.url}")
        dest_dir.mkdir(parents=True, exist_ok=True)
        self.session.wait()
        resp = self._http.get(doc.url, timeout=self.timeout)
        resp.raise_for_status()

        fname = self._safe_filename(doc)
        pdf_path = dest_dir / fname
        pdf_path.write_bytes(resp.content)

        meta = {
            "source_url": doc.url,
            "counselling_body": doc.counselling_body,
            "quota_type": doc.quota_type,
            "year": doc.year,
            "round": doc.round,
            "title": doc.title,
            "scrape_date": _dt.datetime.now().isoformat(timespec="seconds"),
            "http_status": resp.status_code,
            "content_type": resp.headers.get("Content-Type", ""),
            "bytes": len(resp.content),
            "sha256": hashlib.sha256(resp.content).hexdigest(),
        }
        meta_path = pdf_path.with_suffix(pdf_path.suffix + ".meta.json")
        meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
        return pdf_path

    def _safe_filename(self, doc: SourceDocument) -> str:
        base = f"MCC_{doc.quota_type}_{doc.year}_{doc.round}".upper()
        base = re.sub(r"[^A-Z0-9_]+", "_", base)
        return f"{base}.pdf"

    # --------------------------------------------------------------------- parse
    def parse(
        self, file_path: Path, doc: SourceDocument, max_pages: int | None = None
    ) -> list[AllotmentRow]:
        profile = detect_pdf_type(file_path)
        if profile.pdf_type != "text":
            raise ValueError(
                f"PDF '{file_path.name}' looks {profile.pdf_type} "
                f"({profile.n_text_pages}/{profile.n_pages} text pages). "
                "OCR is not implemented in the Phase 1 PoC; aborting rather than "
                "silently mis-parsing."
            )

        rows = extract_table_rows(file_path, max_pages=max_pages)
        mapping = self._find_header_mapping(rows)
        if mapping is None:
            raise ValueError(
                "Could not locate a table header with the expected columns "
                "(rank/quota/institute/course/category) in the PDF."
            )
        required_cols = max(mapping.keys()) + 1

        scrape_date = _dt.datetime.now().isoformat(timespec="seconds")
        out: list[AllotmentRow] = []
        for cells in rows:
            # Legend / notes / footer rows have fewer columns than the data table.
            if len(cells) < required_cols:
                continue
            if self._looks_like_header(cells):
                continue
            row = self._row_from_cells(cells, mapping, doc, scrape_date)
            if row is not None:
                out.append(row)
        return out

    # --------------------------------------------------------- header detection
    def _find_header_mapping(self, rows: list[list[str]]) -> dict | None:
        best: dict | None = None
        best_score = 0
        for cells in rows:
            mapping = self._map_header_cells(cells)
            score = len(set(mapping.values()))
            # Require rank + college + at least one category column.
            has_core = "rank" in mapping.values() and "raw_college_name" in mapping.values()
            has_cat = any(v.endswith("category") for v in mapping.values())
            if has_core and has_cat and score > best_score:
                best = mapping
                best_score = score
        return best

    def _map_header_cells(self, cells: list[str]) -> dict:
        mapping: dict[int, str] = {}
        category_cols: list[int] = []
        for idx, cell in enumerate(cells):
            c = cell.strip().lower()
            if not c:
                continue
            if "category" in c:
                category_cols.append(idx)
                continue
            for kw, field in _HEADER_FIELDS.items():
                if kw in c:
                    mapping.setdefault(idx, field)
                    break
        # Resolve category columns: candidate vs allotted.
        if len(category_cols) == 1:
            mapping[category_cols[0]] = "allotted_category"
        else:
            for idx in category_cols:
                c = cells[idx].strip().lower()
                if "candidate" in c:
                    mapping[idx] = "candidate_category"
                else:  # 'allotted category' or generic
                    mapping[idx] = "allotted_category"
        return mapping

    def _looks_like_header(self, cells: list[str]) -> bool:
        joined = " ".join(c.lower() for c in cells)
        return ("category" in joined) and (
            "rank" in joined or "air" in joined
        ) and ("institute" in joined or "college" in joined)

    # ----------------------------------------------------------- row extraction
    def _row_from_cells(
        self,
        cells: list[str],
        mapping: dict,
        doc: SourceDocument,
        scrape_date: str,
    ) -> AllotmentRow | None:
        get = lambda field: next(  # noqa: E731
            (cells[i] for i, f in mapping.items() if f == field and i < len(cells)),
            "",
        )
        rank_raw = get("rank")
        rank = self._parse_rank(rank_raw)

        raw_college = get("raw_college_name").strip()
        course = get("course").strip()
        allotted_cat = get("allotted_category").strip()
        candidate_cat = get("candidate_category").strip() or None
        quota = get("quota_type").strip() or doc.quota_type

        # A row with no usable content at all is skipped entirely (not flagged).
        if not any([rank_raw, raw_college, course, allotted_cat]):
            return None

        return AllotmentRow(
            rank=rank,
            quota_type=quota,
            raw_college_name=raw_college,
            course=course,
            allotted_category=allotted_cat,
            candidate_category=candidate_cat,
            year=doc.year,
            round=doc.round,
            counselling_body=self.counselling_body,
            source_url=doc.url,
            scrape_date=scrape_date,
            raw={"cells": cells},
        )

    @staticmethod
    def _parse_rank(value: str) -> int | None:
        """Parse a strictly-integer rank.

        Returns None for blanks AND for malformed non-integer values (e.g. the
        decimal '1.01' artifacts seen in the AIIMS-Delhi block of some MCC PDFs).
        Such rows are then flagged for manual review rather than being silently
        coerced into a wrong integer.
        """
        if not value:
            return None
        v = value.strip().replace(",", "")
        if re.fullmatch(r"\d+", v):
            return int(v)
        return None
