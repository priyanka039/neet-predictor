"""Cross-year college-identity merge verification (read-only).

Checks that the same institution resolves to one stable college_id across years,
quantifies year-only / all-years populations, and flags token-subset fragmentation.
"""
from __future__ import annotations

import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pipeline.db import get_connection  # noqa: E402

REF_COLLEGES = [
    "AIIMS, New Delhi",
    "Maulana Azad Medical College",
    "JIPMER PUDUCHERRY",
    "SETH G.S. MEDICAL COLLEGE",
]


def _years_in_db(conn) -> list[int]:
    rows = conn.execute(
        "SELECT DISTINCT year FROM allotments ORDER BY year"
    ).fetchall()
    return [int(r["year"]) for r in rows]


def main() -> None:
    conn = get_connection()
    years = _years_in_db(conn)
    year_set = set(years)

    print("=" * 70)
    print(f"Reference colleges -> SAME college_id across {years}?")
    print("=" * 70)
    for sub in REF_COLLEGES:
        rows = conn.execute(
            "SELECT DISTINCT college_id FROM cutoffs WHERE college_name LIKE ?",
            (f"%{sub}%",),
        ).fetchall()
        ids = sorted({r["college_id"] for r in rows})
        print(f"\n  {sub!r}: matched college_id(s) {ids}")
        for cid in ids:
            yrs = conn.execute(
                "SELECT DISTINCT year FROM allotments WHERE college_id = ? ORDER BY year",
                (cid,),
            ).fetchall()
            yrs = [y["year"] for y in yrs]
            name = conn.execute(
                "SELECT college_name FROM colleges WHERE college_id = ?", (cid,)
            ).fetchone()["college_name"]
            spans = year_set <= set(yrs)
            tag = f"<-- spans all {len(years)} years" if spans else ""
            print(f"    id={cid}  years={yrs}  {tag}")
            print(f"        name: {name[:90]}")
            aliases = conn.execute(
                "SELECT raw_name, first_seen_year FROM college_aliases "
                "WHERE college_id = ? ORDER BY first_seen_year, raw_name",
                (cid,),
            ).fetchall()
            for a in aliases:
                print(f"        alias y{a['first_seen_year']}: {a['raw_name'][:80]}")

    print("\n" + "=" * 70)
    print("Distinct-college counts by year presence")
    print("=" * 70)
    rows = conn.execute(
        "SELECT college_id, GROUP_CONCAT(DISTINCT year) yrs FROM allotments "
        "GROUP BY college_id"
    ).fetchall()
    all_years_count = 0
    single_year: dict[int, int] = {y: 0 for y in years}
    for r in rows:
        yrs = {int(x) for x in r["yrs"].split(",")}
        if yrs == year_set:
            all_years_count += 1
        elif len(yrs) == 1:
            single_year[next(iter(yrs))] += 1
    total = len(rows)
    print(f"  total distinct colleges (all years combined): {total}")
    for y in years:
        print(f"  {y} only : {single_year[y]}")
    print(f"  all {len(years)} years: {all_years_count}")

    print("\n" + "=" * 70)
    print("Token-SUBSET normalized_names on different ids (true fragmentation)")
    print("=" * 70)
    colleges = conn.execute(
        "SELECT college_id, college_name, normalized_name FROM colleges"
    ).fetchall()
    tokmap = {c["college_id"]: set(c["normalized_name"].split()) for c in colleges}
    namemap = {c["college_id"]: c["normalized_name"] for c in colleges}

    buckets: dict[str, list] = defaultdict(list)
    for c in colleges:
        key = " ".join(c["normalized_name"].split()[:2])
        buckets[key].append(c["college_id"])

    flagged = 0
    seen_pairs = set()
    for _key, group in buckets.items():
        if len(group) < 2:
            continue
        for i in range(len(group)):
            for j in range(i + 1, len(group)):
                a, b = group[i], group[j]
                ta, tb = tokmap[a], tokmap[b]
                if ta == tb:
                    continue
                if ta <= tb or tb <= ta:
                    pair = tuple(sorted((a, b)))
                    if pair in seen_pairs:
                        continue
                    seen_pairs.add(pair)
                    flagged += 1
                    extra = (tb - ta) if ta <= tb else (ta - tb)
                    print(f"\n  [SUBSET] same core, extra tokens {sorted(extra)}:")
                    for cid in (a, b):
                        yrs = conn.execute(
                            "SELECT DISTINCT year FROM allotments WHERE college_id=? "
                            "ORDER BY year", (cid,),
                        ).fetchall()
                        yrs = [y["year"] for y in yrs]
                        raw = conn.execute(
                            "SELECT raw_name FROM college_aliases WHERE college_id=? "
                            "LIMIT 1", (cid,),
                        ).fetchone()
                        raws = raw["raw_name"][:80] if raw else "?"
                        print(f"    id={cid} years={yrs} norm={namemap[cid]!r}")
                        print(f"        raw: {raws}")
    if flagged == 0:
        print("  none found -- no same-core colleges split across ids")
    else:
        print(f"\n  >>> {flagged} potential fragmentation pair(s) to review")

    dup = conn.execute(
        "SELECT normalized_name, COUNT(*) n FROM colleges "
        "GROUP BY normalized_name HAVING n > 1"
    ).fetchall()
    print(f"\n  normalized_name shared across >1 college_id: {len(dup)} (must be 0)")

    conn.close()


if __name__ == "__main__":
    main()
