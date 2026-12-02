"""Skeleton tests: app boots, health works, contract parses and stays in sync."""

from pathlib import Path

import yaml
from fastapi.testclient import TestClient

from app.main import app

CONTRACT = Path(__file__).resolve().parents[2] / "contracts" / "openapi.yaml"
EXPECTED_PATHS = {"/health", "/overview", "/workitems/{id}", "/dispatches", "/events/stream"}

client = TestClient(app)


def load_contract() -> dict:
    with CONTRACT.open(encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def test_health_returns_ok() -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_contract_is_valid_yaml_with_expected_paths() -> None:
    contract = load_contract()
    assert contract["openapi"].startswith("3.")
    assert set(contract["paths"]) == EXPECTED_PATHS
    assert contract["paths"]["/events/stream"]["get"]["responses"]["200"]["content"]


def test_overview_schema_declares_required_sections() -> None:
    schema = load_contract()["components"]["schemas"]["Overview"]
    assert set(schema["required"]) == {
        "generatedAt",
        "platform",
        "executors",
        "agents",
        "workitems",
        "kpis",
    }
    platform = load_contract()["components"]["schemas"]["Platform"]
    assert set(platform["required"]) == {"reachable", "latencyMs"}


def test_business_endpoints_are_placeholders() -> None:
    for path in ("/api/overview", "/api/dispatches", "/api/workitems/42", "/api/events/stream"):
        response = client.get(path)
        assert response.status_code == 501
        assert response.json()["error"] == "not_implemented"
