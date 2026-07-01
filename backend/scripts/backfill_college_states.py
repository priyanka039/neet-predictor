"""Backfill colleges.state from parsed MCC address strings."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pipeline.db import get_connection  # noqa: E402
from pipeline.textutil import extract_state_from_college_name  # noqa: E402


def backfill_college_states(conn) -> tuple[int, int]:
    """Populate NULL colleges.state from college_name; leave ambiguous rows NULL."""
    rows = conn.execute(
        "SELECT college_id, college_name, state FROM colleges"
    ).fetchall()
    updated = 0
    already = 0
    for row in rows:
        if row["state"]:
            already += 1
            continue
        inferred = extract_state_from_college_name(row["college_name"])
        if inferred is None:
            continue
        conn.execute(
            "UPDATE colleges SET state = ? WHERE college_id = ?",
            (inferred, row["college_id"]),
        )
        updated += 1
    conn.commit()
    return updated, already


def main() -> None:
    conn = get_connection()
    try:
        updated, already = backfill_college_states(conn)
        total = conn.execute("SELECT COUNT(*) c FROM colleges").fetchone()["c"]
        distinct = conn.execute(
            "SELECT COUNT(DISTINCT state) c FROM colleges "
            "WHERE state IS NOT NULL AND state != ''"
        ).fetchone()["c"]
        nulls = conn.execute(
            "SELECT COUNT(*) c FROM colleges WHERE state IS NULL OR state = ''"
        ).fetchone()["c"]
        print(f"Updated {updated} colleges with inferred state")
        print(f"Already had state: {already}")
        print(f"Still NULL/empty: {nulls}")
        print(f"Distinct states covered: {distinct} / {total} colleges")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
