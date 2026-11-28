"""SQLite repository: CRUD, stats, search, pagination, and legacy migration."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from docuai.core.exceptions import PersistenceError
from docuai.domain.metrics import count_requirements, count_test_cases
from docuai.domain.models import ProjectArtifacts
from docuai.persistence.migrations import MIGRATIONS
from docuai.persistence.repository import ProjectRepository


def _repo(settings, path: Path) -> ProjectRepository:
    return ProjectRepository(settings.database, path)


def _artifacts(**overrides: str) -> ProjectArtifacts:
    base = {
        "analysis": "Analysis",
        "requirements": "FR-01: Track stock\nFR-02: Alert\nfr-01 duplicate",
        "srs": "SRS content",
        "architecture": "Arch",
        "tests": "| FT-01 |\n| IT-01 |\n| AT-01 |",
    }
    base.update(overrides)
    return ProjectArtifacts(**base)


def test_metrics_count_distinct_ids() -> None:
    assert count_requirements("FR-01 FR-02 fr-01") == 2
    assert count_test_cases("FT-01 IT-01 AT-01 FT-01 XT-01") == 3


def test_crud_and_stats(settings, tmp_path: Path) -> None:
    repo = _repo(settings, tmp_path / "db.sqlite")
    assert repo.list_projects() == []

    project_id = repo.save_project("Smart Inventory System", _artifacts())
    record = repo.get_project(project_id)
    assert record is not None
    assert record.project_name == "Smart Inventory System"
    assert record.artifacts == _artifacts()

    stats = repo.get_stats()
    assert (stats.total_projects, stats.total_requirements) == (1, 2)
    assert (stats.total_srs_documents, stats.total_test_cases) == (1, 3)

    assert repo.delete_project(project_id)
    assert repo.get_project(project_id) is None
    assert not repo.delete_project(project_id)


def test_pagination_and_search_with_like_metacharacters(settings, tmp_path: Path) -> None:
    repo = _repo(settings, tmp_path / "db.sqlite")
    for name in ("Alpha system", "Beta 100% app", "Gamma_tool", "Delta platform"):
        repo.save_project(name, _artifacts(srs=""))

    newest_two = repo.list_projects(limit=2)
    assert [p.project_name for p in newest_two] == ["Delta platform", "Gamma_tool"]
    assert [p.project_name for p in repo.list_projects(limit=2, offset=2)] == [
        "Beta 100% app",
        "Alpha system",
    ]
    assert [p.project_name for p in repo.list_projects(search="100%")] == ["Beta 100% app"]
    # Unescaped, "_" would match any char and hit "Alpha system"; escaped, nothing matches.
    assert [p.project_name for p in repo.list_projects(search="a_s")] == []
    assert [p.project_name for p in repo.list_projects(search="a_t")] == ["Gamma_tool"]
    assert repo.get_stats().total_srs_documents == 0


def test_legacy_database_is_migrated_in_place(settings, tmp_path: Path) -> None:
    db_path = tmp_path / "legacy.db"
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            "CREATE TABLE projects(id INTEGER PRIMARY KEY AUTOINCREMENT, project_name TEXT, "
            "analysis TEXT, requirements TEXT, srs TEXT, architecture TEXT, tests TEXT, "
            "created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)"
        )
        conn.execute(
            "INSERT INTO projects(project_name, requirements, tests) VALUES (?, ?, ?)",
            ("Legacy app", "FR-01 FR-02 FR-03", "FT-01"),
        )

    repo = _repo(settings, db_path)
    stats = repo.get_stats()
    assert stats.total_projects == 1
    assert stats.total_requirements == 3
    assert stats.total_test_cases == 1
    record = repo.get_project(1)
    assert record is not None and record.artifacts.analysis == ""

    with sqlite3.connect(db_path) as conn:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == len(MIGRATIONS)


def test_newer_schema_version_is_rejected(settings, tmp_path: Path) -> None:
    db_path = tmp_path / "future.db"
    with sqlite3.connect(db_path) as conn:
        conn.execute(f"PRAGMA user_version = {len(MIGRATIONS) + 1}")
    with pytest.raises(RuntimeError, match="newer"):
        _repo(settings, db_path).ensure_schema()


def test_unwritable_location_raises_persistence_error(settings, tmp_path: Path) -> None:
    blocker = tmp_path / "file"
    blocker.write_text("x")
    with pytest.raises(PersistenceError):
        _repo(settings, blocker / "sub" / "db.sqlite").list_projects()
