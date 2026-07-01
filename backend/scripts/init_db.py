"""Create (or upgrade) the SQLite database from schema.sql.

Usage:
    python scripts/init_db.py
"""
from __future__ import annotations

import sys
from pathlib import Path

# Make the `pipeline` package importable when running this file directly.
BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from pipeline.db import DB_PATH, get_connection, init_db  # noqa: E402


def main() -> None:
    path = init_db()
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name;"
        ).fetchall()
    finally:
        conn.close()
    tables = [r["name"] for r in rows if not r["name"].startswith("sqlite_")]
    print(f"Initialized database at: {path}")
    print(f"Tables ({len(tables)}): {', '.join(tables)}")


if __name__ == "__main__":
    main()
