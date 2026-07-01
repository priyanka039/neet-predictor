"""PDF table extraction with text-vs-scanned detection.

Phase 1 uses pdfplumber for native (text-layer) PDFs. Scanned/image-only PDFs are
detected and reported rather than silently mis-parsed (OCR is a future task).
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pdfplumber

try:  # PyMuPDF is the most reliable text-vs-image detector.
    import fitz  # type: ignore
    _HAS_FITZ = True
except Exception:  # pragma: no cover - fitz should be installed
    _HAS_FITZ = False


@dataclass
class PdfProfile:
    n_pages: int
    pdf_type: str          # 'text' | 'scanned' | 'empty'
    n_text_pages: int
    n_image_pages: int


def detect_pdf_type(file_path: Path) -> PdfProfile:
    """Classify a PDF as text-based, scanned (image-only), or empty.

    A page is considered text if it yields a non-trivial text layer. If most pages
    have no text but do contain images, the document is treated as scanned.
    """
    path = str(file_path)
    n_pages = 0
    n_text_pages = 0
    n_image_pages = 0

    if _HAS_FITZ:
        with fitz.open(path) as doc:
            n_pages = doc.page_count
            for page in doc:
                text = (page.get_text() or "").strip()
                has_text = len(text) >= 20
                has_images = len(page.get_images()) > 0
                if has_text:
                    n_text_pages += 1
                elif has_images:
                    n_image_pages += 1
    else:  # Fallback to pdfplumber-only detection.
        with pdfplumber.open(path) as pdf:
            n_pages = len(pdf.pages)
            for page in pdf.pages:
                text = (page.extract_text() or "").strip()
                if len(text) >= 20:
                    n_text_pages += 1
                elif page.images:
                    n_image_pages += 1

    if n_text_pages == 0:
        pdf_type = "scanned" if n_image_pages > 0 else "empty"
    else:
        pdf_type = "text"

    return PdfProfile(
        n_pages=n_pages,
        pdf_type=pdf_type,
        n_text_pages=n_text_pages,
        n_image_pages=n_image_pages,
    )


def extract_table_rows(
    file_path: Path,
    max_pages: int | None = None,
    progress_every: int = 100,
) -> list[list[str]]:
    """Extract all table rows (as lists of cell strings) across every page.

    Tries pdfplumber's table detection first; if a page yields no tables, falls back
    to splitting extracted text lines on runs of whitespace. Empty cells are kept as
    empty strings so column positions stay aligned.

    `max_pages` caps the number of pages parsed (useful for quick checks). Progress
    is printed every `progress_every` pages because these PDFs can be 1000+ pages.
    """
    import sys

    rows: list[list[str]] = []
    with pdfplumber.open(str(file_path)) as pdf:
        total = len(pdf.pages)
        limit = total if max_pages is None else min(max_pages, total)
        for i in range(limit):
            page = pdf.pages[i]
            tables = page.extract_tables() or []
            if tables:
                for table in tables:
                    for raw_row in table:
                        cells = [(_clean(c)) for c in raw_row]
                        if any(cells):
                            rows.append(cells)
            else:
                text = page.extract_text() or ""
                for line in text.splitlines():
                    line = line.strip()
                    if not line:
                        continue
                    # Split on 2+ spaces (column gaps) as a loose fallback.
                    parts = [p.strip() for p in _split_multispace(line)]
                    if parts:
                        rows.append(parts)
            # Free per-page caches to keep memory bounded on huge PDFs.
            page.flush_cache()
            if progress_every and (i + 1) % progress_every == 0:
                print(f"  ...parsed {i + 1}/{limit} pages "
                      f"({len(rows)} rows so far)", file=sys.stderr)
    return rows


def _clean(cell: object) -> str:
    if cell is None:
        return ""
    return " ".join(str(cell).split())


def _split_multispace(line: str) -> list[str]:
    import re

    return [p for p in re.split(r"\s{2,}", line) if p != ""]
