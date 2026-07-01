"""SQLite engine + schema bootstrap and shared path config."""
from __future__ import annotations

import os
import sqlite3
from pathlib import Path

# pipeline/ -> backend/ -> repo root
REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = REPO_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
PARSED_DIR = DATA_DIR / "parsed"
DB_PATH = DATA_DIR / "neet.db"
SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"


def resolve_db_path() -> Path:
    """Database file path. Override with NEET_DB_PATH on Render persistent disk."""
    override = os.environ.get("NEET_DB_PATH", "").strip()
    if override:
        return Path(override)
    return DB_PATH


def ensure_dirs() -> None:
    """Make sure the default data directories exist."""
    for d in (DATA_DIR, RAW_DIR, PARSED_DIR):
        d.mkdir(parents=True, exist_ok=True)


def schema_is_initialized(conn: sqlite3.Connection) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='cutoffs'",
    ).fetchone()
    return row is not None


def has_prediction_data(conn: sqlite3.Connection) -> bool:
    """True when the DB has ingested cutoff rows (not just empty schema)."""
    if not schema_is_initialized(conn):
        return False
    row = conn.execute(
        "SELECT 1 FROM cutoffs WHERE normalized_percentile IS NOT NULL LIMIT 1",
    ).fetchone()
    return row is not None


def get_connection(db_path: Path | str | None = None) -> sqlite3.Connection:
    """Open a SQLite connection with row access by name and FK enforcement."""
    path = Path(db_path) if db_path is not None else resolve_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    if path == DB_PATH:
        ensure_dirs()
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db(db_path: Path | str | None = None) -> Path:
    """Create all tables from schema.sql (idempotent)."""
    path = Path(db_path) if db_path is not None else resolve_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    if path == DB_PATH:
        ensure_dirs()
    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
    conn = get_connection(path)
    try:
        conn.executescript(schema_sql)
        migrate_schema(conn)
        conn.commit()
    finally:
        conn.close()
    return path


def migrate_schema(conn: sqlite3.Connection) -> None:
    """Apply additive schema patches for databases created before Phase 2."""
    if not schema_is_initialized(conn):
        return

    cols = {r[1] for r in conn.execute("PRAGMA table_info(cutoffs)").fetchall()}
    if "category_percentile" not in cols:
        conn.execute("ALTER TABLE cutoffs ADD COLUMN category_percentile REAL")

    ym_cols = {r[1] for r in conn.execute("PRAGMA table_info(year_meta)").fetchall()}
    for col, typ in (
        ("total_registered", "INTEGER"),
        ("total_appeared", "INTEGER"),
        ("source_url", "TEXT"),
    ):
        if col not in ym_cols:
            conn.execute(f"ALTER TABLE year_meta ADD COLUMN {col} {typ}")

    q_cols = {r[1] for r in conn.execute("PRAGMA table_info(qualifiers)").fetchall()}
    if "total_appeared" not in q_cols:
        conn.execute("ALTER TABLE qualifiers ADD COLUMN total_appeared INTEGER")

    if "disruption_flag" not in ym_cols:
        conn.execute(
            "ALTER TABLE year_meta ADD COLUMN disruption_flag INTEGER DEFAULT 0"
        )
    if "disruption_note" not in ym_cols:
        conn.execute("ALTER TABLE year_meta ADD COLUMN disruption_note TEXT")

    _seed_disruption_flags(conn)


def _seed_disruption_flags(conn: sqlite3.Connection) -> None:
    """Known disrupted cycles — idempotent updates on year_meta rows."""
    flags = (
        (
            2024,
            1,
            (
                "NEET UG 2024 grace-marks controversy, re-evaluation, and "
                "Supreme-Court-ordered retests for affected candidates; "
                "UR cutoff predictability degraded in backtests for this cycle."
            ),
        ),
    )
    for year, flag, note in flags:
        conn.execute(
            "UPDATE year_meta SET disruption_flag = ?, disruption_note = ? WHERE year = ?",
            (flag, note, year),
        )
