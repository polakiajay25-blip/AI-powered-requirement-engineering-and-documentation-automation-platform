"""Command-line interface behaviour and exit codes."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from docuai import cli
from tests.helpers import PROJECT_IDEA


@pytest.fixture(autouse=True)
def _use_test_container(monkeypatch: pytest.MonkeyPatch, container) -> None:
    monkeypatch.setattr(cli, "get_container", lambda: container)


def test_generate_json_without_saving(capsys: pytest.CaptureFixture[str], container) -> None:
    assert cli.main(["generate", PROJECT_IDEA, "--no-save", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["project_id"] is None
    assert "FR-01" in payload["artifacts"]["requirements"]
    assert container.repository.get_stats().total_projects == 0


def test_generate_then_list_and_export(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    assert cli.main(["generate", PROJECT_IDEA]) == 0
    capsys.readouterr()

    assert cli.main(["list-projects", "--json"]) == 0
    projects = json.loads(capsys.readouterr().out)
    assert len(projects) == 1

    assert cli.main(["export", str(projects[0]["id"]), "pdf", "-o", str(tmp_path)]) == 0
    exported = list(tmp_path.glob("*.pdf"))
    assert len(exported) == 1 and exported[0].read_bytes().startswith(b"%PDF")


def test_domain_errors_return_failure_exit_code(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["generate", "hi"]) == 1
    assert "error:" in capsys.readouterr().err
    assert cli.main(["export", "999", "txt"]) == 1


def test_usage_errors_exit_with_code_2() -> None:
    with pytest.raises(SystemExit) as exc:
        cli.main(["export", "1", "exe"])
    assert exc.value.code == 2
