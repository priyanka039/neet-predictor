"""Download neet.db at deploy time (for hosts without shell/disk, e.g. Render free).

Usage (Render build command):
    pip install -r requirements.txt && python scripts/init_db.py && python scripts/fetch_db.py

Set env var NEET_DB_URL to a direct download link (GitHub Release asset, etc.).
If data/neet.db already exists in the repo clone, this script is a no-op.
"""
from __future__ import annotations

import os
import sys
import urllib.request
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
DB_PATH = REPO_ROOT / "data" / "neet.db"
MIN_BYTES = 1_000_000  # reject tiny/empty downloads (~1 MB)


def main() -> None:
    if DB_PATH.exists() and DB_PATH.stat().st_size >= MIN_BYTES:
        print(f"neet.db already present ({DB_PATH.stat().st_size:,} bytes)")
        return

    url = os.environ.get("NEET_DB_URL", "").strip()
    if not url:
        print(
            "ERROR: No prediction database on server.\n"
            "Free Render has no shell/disk — use ONE of:\n"
            "  1) Commit data/neet.db to git (~22 MB), push, redeploy\n"
            "  2) Set NEET_DB_URL to a direct download link (GitHub Release)\n"
            "See DEPLOY.md",
            file=sys.stderr,
        )
        sys.exit(1)

    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    print(f"Downloading neet.db from NEET_DB_URL …")
    urllib.request.urlretrieve(url, DB_PATH)
    size = DB_PATH.stat().st_size
    if size < MIN_BYTES:
        DB_PATH.unlink(missing_ok=True)
        print(f"ERROR: download too small ({size} bytes) — check NEET_DB_URL", file=sys.stderr)
        sys.exit(1)
    print(f"Saved neet.db ({size:,} bytes) to {DB_PATH}")


if __name__ == "__main__":
    main()
