"""
Pytest unit and integration tests for internal_app (REST APIs, Strawberry GraphQL, and UI static files).
"""

import os
import pytest
from fastapi.testclient import TestClient

# Disable chaos for deterministic test results
os.environ["CHAOS_ENABLED"] = "false"

from cobaye_api.main import app

client = TestClient(app)


def test_internal_system_status_rest():
    """GET /internal/api/v1/system/status should return 200 with telemetry metrics."""
    response = client.get("/internal/api/v1/system/status")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert "uptime_seconds" in data
    assert "cpu_load_percent" in data
    assert "memory_usage_percent" in data
    assert "active_incidents_count" in data


def test_internal_incidents_rest_crud():
    """Test REST incident creation and listing."""
    # List incidents
    res_list = client.get("/internal/api/v1/incidents")
    assert res_list.status_code == 200
    assert isinstance(res_list.json(), list)

    # Create new incident
    new_inc = {
        "title": "Database connection delay",
        "endpoint": "/orders",
        "severity": "HIGH",
        "error_message": "Connection pool exhausted",
        "latency_ms": 1950.0
    }
    res_create = client.post("/internal/api/v1/incidents", json=new_inc)
    assert res_create.status_code == 201
    created = res_create.json()
    assert created["title"] == "Database connection delay"
    assert created["status"] == "OPEN"
    inc_id = created["id"]

    # Trigger Self-Healing
    heal_payload = {
        "strategy": "circuit_breaker",
        "details": "Circuit breaker opened for /orders"
    }
    res_heal = client.post(f"/internal/api/v1/incidents/{inc_id}/heal", json=heal_payload)
    assert res_heal.status_code == 200
    heal_data = res_heal.json()
    assert heal_data["incident_id"] == inc_id
    assert heal_data["strategy"] == "circuit_breaker"


def test_internal_graphql_query():
    """POST /internal/graphql should execute Strawberry GraphQL queries successfully."""
    gql_query = """
    query {
      systemHealth {
        status
        cpuLoadPercent
        chaosEnabled
      }
      incidents {
        id
        title
        endpoint
        status
      }
    }
    """
    response = client.post("/internal/graphql", json={"query": gql_query})
    assert response.status_code == 200
    data = response.json()
    assert "data" in data
    assert "systemHealth" in data["data"]
    assert data["data"]["systemHealth"]["status"] == "healthy"
    assert isinstance(data["data"]["incidents"], list)


def test_internal_graphql_mutation():
    """POST /internal/graphql should execute Strawberry GraphQL mutations successfully."""
    gql_mutation = """
    mutation {
      toggleChaos(enabled: false)
    }
    """
    response = client.post("/internal/graphql", json={"query": gql_mutation})
    assert response.status_code == 200
    data = response.json()
    assert "data" in data
    assert data["data"]["toggleChaos"] is False


def test_internal_ui_static_files():
    """GET /internal/ui/ should serve the web application HTML interface."""
    response = client.get("/internal/ui/")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "Internal App Console" in response.text
