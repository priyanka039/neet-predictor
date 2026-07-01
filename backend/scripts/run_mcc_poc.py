"""End-to-end MCC AIQ Round 1 2025 proof-of-concept.

Flow: discover (or use --pdf) -> download (raw + meta) -> parse -> validate/flag
-> load allotments -> derive cutoffs -> print coverage summary.

Usage:
    python scripts/run_mcc_poc.py
    python scripts/run_mcc_poc.py --pdf data/raw/MCC_AIQ_2025_R1.pdf --source-url <url>
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from pipeline.db import PARSED_DIR, RAW_DIR, get_connection, init_db  # noqa: E402
from pipeline.load import load_allotments, log_scrape  # noqa: E402
from pipeline.parsers.pdf_tables import detect_pdf_type  # noqa: E402
from pipeline.scrapers.base import SourceDocument  # noqa: E402
from pipeline.scrapers.mcc import MCCScraper  # noqa: E402


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="MCC AIQ Round 1 2025 PoC")
    p.add_argument("--year", type=int, default=2025)
    p.add_argument("--round", default="R1")
    p.add_argument("--pdf", default=None, help="Use a local PDF instead of downloading")
    p.add_argument("--source-url", default="manual-download", help="Source URL for a local PDF")
    p.add_argument("--max-pages", type=int, default=None,
                   help="Cap pages parsed (for quick checks; default: all)")
    return p.parse_args()


def obtain_document(scraper: MCCScraper, args: argparse.Namespace) -> tuple[Path, SourceDocument]:
    """Return (pdf_path, doc), either from a local file or by live discovery."""
    if args.pdf:
        pdf_path = Path(args.pdf)
        if not pdf_path.is_absolute():
            pdf_path = (BACKEND_DIR.parent / args.pdf).resolve()
        if not pdf_path.exists():
            raise FileNotFoundError(f"--pdf not found: {pdf_path}")
        doc = SourceDocument(
            url=args.source_url, year=args.year, round=args.round,
            quota_type="AIQ", counselling_body="MCC", title="local file",
        )
        print(f"Using local PDF: {pdf_path}")
        return pdf_path, doc

    print(f"Discovering MCC AIQ Round {args.round} {args.year} allotment PDF ...")
    docs = scraper.discover(args.year, args.round)
    if not docs:
        raise SystemExit(
            "No matching PDF found via automated discovery.\n"
            "The MCC site may have moved/JS-rendered the archive links.\n"
            "Workaround: download the AIQ Round 1 2025 allotment PDF manually into "
            "data/raw/ and re-run:\n"
            "    python scripts/run_mcc_poc.py --pdf data/raw/<file>.pdf --source-url <url>"
        )
    doc = docs[0]
    print(f"Found: {doc.title or doc.url}\n  {doc.url}")
    print("Downloading (polite delay + robots.txt respected) ...")
    pdf_path = scraper.download(doc, RAW_DIR)
    print(f"Saved raw PDF + meta sidecar to: {pdf_path}")
    return pdf_path, doc


def print_summary(conn, profile, result, doc) -> None:
    line = "=" * 64
    print(f"\n{line}\nMCC PoC COVERAGE SUMMARY\n{line}")
    print(f"Source URL        : {doc.url}")
    print(f"PDF type          : {profile.pdf_type} "
          f"({profile.n_text_pages}/{profile.n_pages} text pages)")
    print(f"Rows parsed       : {result.rows_parsed}")
    print(f"Rows valid        : {result.rows_valid}")
    print(f"Rows flagged      : {result.rows_flagged}"
          + (f"  -> {result.review_csv}" if result.review_csv else ""))
    print(f"Allotments loaded : {result.allotments_inserted}")
    print(f"Cutoffs derived   : {result.cutoffs_derived}")

    def scalar(sql: str) -> int:
        return int(conn.execute(sql).fetchone()[0])

    print("\nDistinct entities:")
    print(f"  colleges        : {scalar('SELECT COUNT(*) FROM colleges')}")
    print(f"  college aliases : {scalar('SELECT COUNT(*) FROM college_aliases')}")
    print(f"  courses         : {scalar('SELECT COUNT(DISTINCT course) FROM allotments')}")
    print(f"  categories      : {scalar('SELECT COUNT(DISTINCT allotted_category) FROM allotments')}")

    print("\nAllotments by category (allotted_category):")
    for r in conn.execute(
        "SELECT allotted_category, COUNT(*) n FROM allotments "
        "GROUP BY allotted_category ORDER BY n DESC"
    ).fetchall():
        print(f"  {r['allotted_category']:<10} {r['n']}")

    print("\nSample derived cutoffs (top colleges by closing rank, MBBS):")
    rows = conn.execute(
        "SELECT college_name, course, category, opening_rank, closing_rank, "
        "       total_seats_category "
        "FROM cutoffs WHERE course = 'MBBS' "
        "ORDER BY closing_rank ASC LIMIT 12"
    ).fetchall()
    print(f"  {'college':<42} {'cat':<8} {'open':>7} {'close':>7} {'seats':>5}")
    for r in rows:
        name = (r["college_name"] or "")[:40]
        print(f"  {name:<42} {r['category']:<8} {r['opening_rank']:>7} "
              f"{r['closing_rank']:>7} {r['total_seats_category']:>5}")
    print(line)


def main() -> None:
    args = parse_args()
    init_db()
    scraper = MCCScraper()

    pdf_path, doc = obtain_document(scraper, args)
    profile = detect_pdf_type(pdf_path)
    print(f"PDF profile: {profile.pdf_type} "
          f"({profile.n_text_pages}/{profile.n_pages} text pages)")

    print("Parsing allotment rows ...")
    rows = scraper.parse(pdf_path, doc, max_pages=args.max_pages)
    print(f"Parsed {len(rows)} candidate rows.")

    conn = get_connection()
    try:
        review_csv = PARSED_DIR / f"mcc_{args.year}_{args.round.lower()}_review.csv"
        result = load_allotments(conn, rows, review_csv)
        status = "flagged" if result.rows_flagged else "ok"
        log_scrape(
            conn, source_url=doc.url, file_path=str(pdf_path), status=status,
            rows_parsed=result.rows_parsed, rows_flagged=result.rows_flagged,
        )
        print_summary(conn, profile, result, doc)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
