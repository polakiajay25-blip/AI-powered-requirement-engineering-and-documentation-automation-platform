"""Forward-only SQLite schema migrations tracked with ``PRAGMA user_version``.

Migrations are append-only: never edit a released migration, add a new one instead.
Migration 1 is compatible with the legacy (pre-2.0) ``projects`` table, so existing
databases are upgraded in place without data loss.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable, Sequence

from docuai.core.logging import get_logger
from docuai.domain.metrics import count_requirements, count_test_cases

logger = get_logger(__name__)

Migration = Callable[[sqlite3.Connection], None]


def _create_projects_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS projects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_name TEXT,
            analysis TEXT,
            requirements TEXT,
            srs TEXT,
            architecture TEXT,
            tests TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """
    )


def _add_metric_columns(conn: sqlite3.Connection) -> None:
    existing = {row[1] for row in conn.execute("PRAGMA table_info(projects)")}
    for column in ("requirement_count", "test_case_count"):
        if column not in existing:
            conn.execute(f"ALTER TABLE projects ADD COLUMN {column} INTEGER NOT NULL DEFAULT 0")
    rows = conn.execute("SELECT id, requirements, tests FROM projects").fetchall()
    conn.executemany(
        "UPDATE projects SET requirement_count = ?, test_case_count = ? WHERE id = ?",
        [
            (count_requirements(req or ""), count_test_cases(tests or ""), pid)
            for pid, req, tests in rows
        ],
    )


def _add_created_at_index(conn: sqlite3.Connection) -> None:
    conn.execute("CREATE INDEX IF NOT EXISTS idx_projects_created_at ON projects(created_at)")


MIGRATIONS: Sequence[Migration] = (
    _create_projects_table,
    _add_metric_columns,
    _add_created_at_index,
)


def apply_migrations(conn: sqlite3.Connection) -> int:
    """Apply pending migrations transactionally. Returns the resulting schema version."""
    current = int(conn.execute("PRAGMA user_version").fetchone()[0])
    target = len(MIGRATIONS)
    if current > target:
        raise RuntimeError(
            f"Database schema version {current} is newer than this application supports "
            f"({target}). Upgrade DocuAI before using this database."
        )
    for version in range(current + 1, target + 1):
        logger.info("Applying database migration %d", version)
        with conn:
            MIGRATIONS[version - 1](conn)
            conn.execute(f"PRAGMA user_version = {version}")
    return target
