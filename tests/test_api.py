"""REST API integration tests (in-process, no network or LLM required)."""

from __future__ import annotations

import httpx
import pytest
from fastapi.testclient import TestClient

from docuai.api.app import REQUEST_ID_HEADER, create_app
from docuai.llm.client import LLMClient, LLMHealth
from tests.helpers import PROJECT_IDEA


@pytest.fixture
def client(container) -> TestClient:
    return TestClient(create_app(container), raise_server_exceptions=False)


@pytest.fixture
def prefix(settings) -> str:
    return settings.api.prefix


def test_liveness_and_request_id(client: TestClient) -> None:
    resp = client.get("/health", headers={REQUEST_ID_HEADER: "abc123"})
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"
    assert resp.headers[REQUEST_ID_HEADER] == "abc123"


def test_readiness_reports_degraded_when_llm_down(client: TestClient, monkeypatch) -> None:
    monkeypatch.setattr(
        LLMClient,
        "check_health",
        lambda self: LLMHealth(False, "http://x", "m", False, [], "refused"),
    )
    resp = client.get("/health/ready")
    assert resp.status_code == 503
    assert resp.json()["status"] == "degraded"
    assert resp.json()["database_ok"] is True


def test_full_project_lifecycle(client: TestClient, prefix: str) -> None:
    gen = client.post(f"{prefix}/generation/full", json={"project_idea": PROJECT_IDEA})
    assert gen.status_code == 201
    body = gen.json()
    project_id = body["project_id"]
    assert "FR-01" in body["artifacts"]["requirements"]

    listing = client.get(f"{prefix}/projects", params={"limit": 10})
    assert [p["id"] for p in listing.json()] == [project_id]

    detail = client.get(f"{prefix}/projects/{project_id}")
    assert detail.status_code == 200
    assert detail.json()["artifacts"]["tests"].startswith("| Test Case ID")

    for fmt in ("txt", "docx", "pdf"):
        exported = client.get(f"{prefix}/projects/{project_id}/export/{fmt}")
        assert exported.status_code == 200
        assert "attachment" in exported.headers["content-disposition"]
        assert len(exported.content) > 10

    stats = client.get(f"{prefix}/projects/stats").json()
    assert stats == {
        "total_projects": 1,
        "total_requirements": 2,
        "total_srs_documents": 1,
        "total_test_cases": 3,
    }

    assert client.delete(f"{prefix}/projects/{project_id}").status_code == 204
    missing = client.get(f"{prefix}/projects/{project_id}")
    assert missing.status_code == 404
    assert missing.json()["request_id"]


def test_validation_and_format_errors(client: TestClient, prefix: str) -> None:
    assert (
        client.post(f"{prefix}/generation/analysis", json={"project_idea": "hi"}).status_code == 400
    )
    assert client.post(f"{prefix}/generation/analysis", json={}).status_code == 422
    assert client.get(f"{prefix}/projects/1/export/exe").status_code == 422
    assert client.get(f"{prefix}/projects", params={"limit": 0}).status_code == 422


@pytest.mark.parametrize(
    ("error", "status"),
    [(httpx.ReadTimeout("slow"), 504), (httpx.ConnectError("down"), 503), (KeyError("x"), 502)],
)
def test_llm_failures_map_to_gateway_statuses(
    client: TestClient, prefix: str, backend, error, status: int
) -> None:
    backend.failures.extend([error] * 10)
    resp = client.post(f"{prefix}/generation/analysis", json={"project_idea": PROJECT_IDEA})
    assert resp.status_code == status
    assert resp.json()["detail"]


def test_unexpected_errors_do_not_leak_details(
    client: TestClient, prefix: str, container, monkeypatch
) -> None:
    def explode(*_args, **_kwargs):
        raise RuntimeError("secret internal path /etc/passwd")

    monkeypatch.setattr(container.repository, "get_stats", explode)
    resp = client.get(f"{prefix}/projects/stats")
    assert resp.status_code == 500
    assert "secret" not in resp.text
