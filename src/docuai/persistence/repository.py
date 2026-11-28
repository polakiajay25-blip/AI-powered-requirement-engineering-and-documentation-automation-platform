"""Thread-safe SQLite repository for generated projects."""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from docuai.config.settings import DatabaseSettings
from docuai.core.exceptions import PersistenceError
from docuai.core.logging import get_logger
from docuai.domain.metrics import count_requirements, count_test_cases
from docuai.domain.models import (
    ArtifactKind,
    DashboardStats,
    ProjectArtifacts,
    ProjectRecord,
    ProjectSummary,
)
from docuai.persistence.migrations import apply_migrations

logger = get_logger(__name__)

_ARTIFACT_COLUMNS = tuple(kind.value for kind in ArtifactKind)
_SUMMARY_COLUMNS = "id, project_name, created_at"
_LIKE_ESCAPE = "\\"


def _escape_like(term: str) -> str:
    return (
        term.replace(_LIKE_ESCAPE, _LIKE_ESCAPE * 2)
        .replace("%", f"{_LIKE_ESCAPE}%")
        .replace("_", f"{_LIKE_ESCAPE}_")
    )


class ProjectRepository:
    """SQLite-backed project storage.

    A short-lived connection is opened per operation, which is safe across threads
    (FastAPI worker pool, Streamlit sessions). The schema is migrated lazily once.
    """

    def __init__(self, cfg: DatabaseSettings, db_path: Path) -> None:
        self._cfg = cfg
        self._db_path = db_path
        self._schema_lock = threading.Lock()
        self._schema_ready = False

    @property
    def db_path(self) -> Path:
        return self._db_path

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        try:
            self._db_path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(str(self._db_path), timeout=self._cfg.connect_timeout_seconds)
        except (OSError, sqlite3.Error) as exc:
            raise PersistenceError(f"Cannot open database {self._db_path}: {exc}") from exc
        conn.row_factory = sqlite3.Row
        try:
            with conn:  # commits on success, rolls back on exception
                yield conn
        except sqlite3.Error as exc:
            logger.exception("Database operation failed")
            raise PersistenceError(f"Database operation failed: {exc}") from exc
        finally:
            conn.close()

    def ensure_schema(self) -> None:
        """Apply pending migrations once per process."""
        with self._schema_lock:
            if self._schema_ready:
                return
            with self._connect() as conn:
                conn.execute(f"PRAGMA journal_mode={self._cfg.journal_mode}")
                version = apply_migrations(conn)
            self._schema_ready = True
            logger.info("Database ready at %s (schema v%d)", self._db_path, version)

    # -- commands ---------------------------------------------------------------------
    def save_project(self, project_name: str, artifacts: ProjectArtifacts) -> int:
        """Persist a generated project and return its ID."""
        self.ensure_schema()
        columns = ("project_name", *_ARTIFACT_COLUMNS, "requirement_count", "test_case_count")
        values = (
            project_name,
            *(artifacts.get(kind) for kind in ArtifactKind),
            count_requirements(artifacts.requirements),
            count_test_cases(artifacts.tests),
        )
        placeholders = ", ".join("?" for _ in columns)
        with self._connect() as conn:
            cursor = conn.execute(
                f"INSERT INTO projects ({', '.join(columns)}) VALUES ({placeholders})", values
            )
            if cursor.lastrowid is None:
                raise PersistenceError("Insert did not return a row id.")
            return int(cursor.lastrowid)

    def delete_project(self, project_id: int) -> bool:
        """Delete a project; returns True when a row was removed."""
        self.ensure_schema()
        with self._connect() as conn:
            return conn.execute("DELETE FROM projects WHERE id = ?", (project_id,)).rowcount > 0

    # -- queries ----------------------------------------------------------------------
    def list_projects(
        self, limit: int | None = None, offset: int = 0, search: str | None = None
    ) -> list[ProjectSummary]:
        """Newest-first project summaries with optional name filter and pagination."""
        self.ensure_schema()
        sql = f"SELECT {_SUMMARY_COLUMNS} FROM projects"
        params: list[object] = []
        if search and search.strip():
            sql += f" WHERE project_name LIKE ? ESCAPE '{_LIKE_ESCAPE}'"
            params.append(f"%{_escape_like(search.strip())}%")
        sql += " ORDER BY id DESC LIMIT ? OFFSET ?"
        params.extend([limit if limit and limit > 0 else -1, max(offset, 0)])
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [
            ProjectSummary(
                id=int(r["id"]),
                project_name=str(r["project_name"] or ""),
                created_at=str(r["created_at"] or ""),
            )
            for r in rows
        ]

    def get_project(self, project_id: int) -> ProjectRecord | None:
        """Fetch one full project record."""
        self.ensure_schema()
        with self._connect() as conn:
            row = conn.execute(
                f"SELECT {_SUMMARY_COLUMNS}, {', '.join(_ARTIFACT_COLUMNS)} "
                "FROM projects WHERE id = ?",
                (project_id,),
            ).fetchone()
        if row is None:
            return None
        return ProjectRecord(
            id=int(row["id"]),
            project_name=str(row["project_name"] or ""),
            created_at=str(row["created_at"] or ""),
            artifacts=ProjectArtifacts.from_mapping({c: row[c] for c in _ARTIFACT_COLUMNS}),
        )

    def get_stats(self) -> DashboardStats:
        """Aggregate metrics computed in SQL."""
        self.ensure_schema()
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT COUNT(*) AS total,
                       COALESCE(SUM(requirement_count), 0) AS reqs,
                       COALESCE(SUM(CASE WHEN TRIM(COALESCE(srs, '')) <> '' THEN 1 ELSE 0 END), 0)
                           AS srs_docs,
                       COALESCE(SUM(test_case_count), 0) AS tests
                FROM projects
                """
            ).fetchone()
        return DashboardStats(
            total_projects=int(row["total"]),
            total_requirements=int(row["reqs"]),
            total_srs_documents=int(row["srs_docs"]),
            total_test_cases=int(row["tests"]),
        )
