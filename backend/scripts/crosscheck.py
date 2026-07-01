"""Independent cross-check of derived cutoffs against the raw source PDF.

Re-reads the PDF from scratch (not via the loader) and recomputes
opening/closing/seats per (quota, category) for one or more college substrings, then
prints them next to the values stored in the cutoffs table. Matching values mean the
end-to-end aggregation logic is trustworthy for those cells.

Cutoffs are keyed by (college, course, quota_type, category, year, round), so the
comparison is done per (quota, category) -- not per category alone.

Usage:
    python scripts/crosscheck.py --pdf data/raw/MCC_AIQ_2024_R1.pdf \
        --college "AIIMS, New Delhi" --college "Maulana Azad Medical College" \
        --course MBBS
"""
from __future__ import annotations

import argparse
import re
import sys
from collections import defaultdict
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import pdfplumber  # noqa: E402

from pipeline.db import get_connection  # noqa: E402
from pipeline.textutil import normalize_category, normalize_course  # noqa: E402


def canon_cat(raw: str) -> str:
    vertical, is_pwd = normalize_category(raw)
    if not vertical:
        return raw.strip().upper()
    return f"{vertical}-PwD" if is_pwd else vertical


def recompute_from_pdf(pdf_path: Path, subs: list[str], course: str):
    """One PDF pass. Returns {college_sub: {(quota,cat): (open,close,seats)}}."""
    subs_l = [s.lower() for s in subs]
    course_norm = normalize_course(course)
    buckets: dict[str, dict[tuple[str, str], list[int]]] = {
        s: defaultdict(list) for s in subs
    }
    with pdfplumber.open(str(pdf_path)) as pdf:
        for page in pdf.pages:
            for t in page.extract_tables() or []:
                for r in t:
                    row = [(" ".join(str(c).split()) if c else "") for c in r]
                    if len(row) < 7:
                        continue
                    rank_raw, quota, institute, crs, cat = (
                        row[1], row[2], row[3], row[4], row[5]
                    )
                    if not institute:
                        continue
                    if normalize_course(crs or "") != course_norm:
                        continue
                    v = (rank_raw or "").strip().replace(",", "")
                    if not re.fullmatch(r"\d+", v):
                        continue
                    inst_l = institute.lower()
                    for s, sl in zip(subs, subs_l):
                        if sl in inst_l:
                            buckets[s][(quota.strip(), canon_cat(cat or ""))].append(int(v))
            page.flush_cache()
    out = {}
    for s, b in buckets.items():
        out[s] = {k: (min(rs), max(rs), len(rs)) for k, rs in b.items() if rs}
    return out


def db_cutoffs(college_sub: str, course: str, year: int | None = None):
    """DB cutoffs for a college substring, keyed by (quota, category).

    Aggregates across any canonical college_ids whose name matches the substring, so
    fragmentation (if any) would surface as a mismatch rather than be hidden. When
    `year` is given, only that year's cutoffs are compared (needed once the DB holds
    multiple years).
    """
    sql = (
        "SELECT quota_type, category, "
        "       MIN(opening_rank) o, MAX(closing_rank) c, SUM(total_seats_category) s "
        "FROM cutoffs WHERE course = ? AND college_name LIKE ?"
    )
    params: list = [normalize_course(course), f"%{college_sub}%"]
    if year is not None:
        sql += " AND year = ?"
        params.append(year)
    sql += " GROUP BY quota_type, category"
    conn = get_connection()
    try:
        rows = conn.execute(sql, params).fetchall()
    finally:
        conn.close()
    return {(r["quota_type"].strip(), r["category"]): (r["o"], r["c"], r["s"]) for r in rows}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--college", action="append", required=True,
                    help="college-name substring (repeatable)")
    ap.add_argument("--course", default="MBBS")
    ap.add_argument("--year", type=int, default=None,
                    help="restrict DB comparison to this year (match the PDF's year)")
    args = ap.parse_args()

    pdf_path = Path(args.pdf)
    if not pdf_path.is_absolute():
        pdf_path = (BACKEND_DIR.parent / args.pdf).resolve()

    print(f"PDF: {pdf_path}\nCourse: {args.course}\n(one PDF pass for "
          f"{len(args.college)} college(s))\n")
    from_pdf = recompute_from_pdf(pdf_path, args.college, args.course)

    overall_ok = True
    for sub in args.college:
        pdf_b = from_pdf.get(sub, {})
        db_b = db_cutoffs(sub, args.course, year=args.year)
        keys = sorted(set(pdf_b) | set(db_b))
        print(f"=== college~'{sub}' ({len(keys)} quota/category cells) ===")
        hdr = f"  {'quota':<24} {'cat':<8} {'PDF o/c/seats':<22} {'DB o/c/seats':<22} match"
        print(hdr)
        col_ok = True
        for k in keys:
            p = pdf_b.get(k)
            d = db_b.get(k)
            ok = p == d
            col_ok = col_ok and ok
            overall_ok = overall_ok and ok
            ps = f"{p[0]}/{p[1]}/{p[2]}" if p else "-"
            ds = f"{d[0]}/{d[1]}/{d[2]}" if d else "-"
            print(f"  {k[0][:24]:<24} {k[1]:<8} {ps:<22} {ds:<22} "
                  f"{'OK' if ok else 'MISMATCH'}")
        print(f"  -> {'ALL MATCH' if col_ok else 'MISMATCH'}\n")

    print("OVERALL:", "ALL MATCH" if overall_ok else "MISMATCH FOUND")


if __name__ == "__main__":
    main()
