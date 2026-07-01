"""One-time migration: collapse college_ids that the manual override map unifies.

The structural normalizer cannot safely merge a few area-vs-city duplicates, so
`textutil._MANUAL_KEY_OVERRIDES` maps their key to a canonical key. A FRESH reload
already honours that map (resolve_college calls normalize_college_name). This script
applies the same collapse IN PLACE to the current DB so we don't have to re-parse
the PDFs: it re-points allotments + aliases to the canonical college_id, deletes the
now-empty college rows, and rebuilds the cutoffs table.
"""
from __future__ import annotations

import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pipeline.db import get_connection  # noqa: E402
from pipeline.load import derive_cutoffs  # noqa: E402
from pipeline.textutil import _MANUAL_KEY_OVERRIDES  # noqa: E402


def main() -> None:
    conn = get_connection()

    before = conn.execute("SELECT COUNT(*) FROM colleges").fetchone()[0]

    # Group existing colleges by their canonical (override-applied) key.
    rows = conn.execute("SELECT college_id, normalized_name FROM colleges").fetchall()
    groups: dict[str, list[tuple[int, str]]] = defaultdict(list)
    for r in rows:
        canon = _MANUAL_KEY_OVERRIDES.get(r["normalized_name"], r["normalized_name"])
        groups[canon].append((int(r["college_id"]), r["normalized_name"]))

    merges: list[tuple[int, int, str]] = []  # (from_id, into_id, canon)
    for canon, items in groups.items():
        if len(items) < 2:
            continue
        # Canonical id = the one whose stored key already equals canon (the shorter
        # core key); fall back to the lowest id.
        canon_ids = [cid for cid, n in items if n == canon]
        into_id = canon_ids[0] if canon_ids else min(cid for cid, _ in items)
        for cid, _n in items:
            if cid != into_id:
                merges.append((cid, into_id, canon))

    if not merges:
        print("No fragments to merge (DB already canonical).")
        conn.close()
        return

    # Clear derived cutoffs up front so deleting a stale college row can't trip the
    # cutoffs->colleges foreign key. They are rebuilt from allotments at the end.
    conn.execute("DELETE FROM cutoffs")

    for from_id, into_id, canon in merges:
        a_from = conn.execute(
            "SELECT raw_name FROM college_aliases WHERE college_id=? LIMIT 1", (from_id,)
        ).fetchone()
        a_into = conn.execute(
            "SELECT raw_name FROM college_aliases WHERE college_id=? LIMIT 1", (into_id,)
        ).fetchone()
        n_all = conn.execute(
            "SELECT COUNT(*) FROM allotments WHERE college_id=?", (from_id,)
        ).fetchone()[0]
        print(f"\nMERGE id={from_id} -> id={into_id}  (canonical key: {canon!r})")
        print(f"  from raw: {a_from['raw_name'][:80] if a_from else '?'}")
        print(f"  into raw: {a_into['raw_name'][:80] if a_into else '?'}")
        print(f"  re-pointing {n_all} allotment rows")

        conn.execute(
            "UPDATE allotments SET college_id=? WHERE college_id=?", (into_id, from_id)
        )
        conn.execute(
            "UPDATE college_aliases SET college_id=? WHERE college_id=?",
            (into_id, from_id),
        )
        conn.execute("DELETE FROM colleges WHERE college_id=?", (from_id,))
        # Make the canonical college + all its aliases carry the canonical key.
        conn.execute(
            "UPDATE colleges SET normalized_name=? WHERE college_id=?", (canon, into_id)
        )
        conn.execute(
            "UPDATE college_aliases SET normalized_name=? WHERE college_id=?",
            (canon, into_id),
        )

    # Rebuild cutoffs from the (now re-pointed) allotments.
    n_cut = derive_cutoffs(conn)
    conn.commit()

    after = conn.execute("SELECT COUNT(*) FROM colleges").fetchone()[0]
    print(f"\ncolleges: {before} -> {after}   cutoffs rebuilt: {n_cut}")
    conn.close()


if __name__ == "__main__":
    main()
