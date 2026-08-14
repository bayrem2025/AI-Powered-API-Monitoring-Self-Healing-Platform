"""
Tests Pytest pour l'API cobaye.
Utilise TestClient de FastAPI (synchrone) avec le chaos désactivé.
"""

import os
import pytest

# Désactive le chaos pour des tests déterministes
os.environ["CHAOS_ENABLED"] = "false"

from fastapi.testclient import TestClient
from cobaye_api.main import app

client = TestClient(app)


def test_health_returns_200():
    """GET /health doit retourner 200 avec les champs status, version et uptime_seconds."""
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert "version" in data
    assert "uptime_seconds" in data


def test_users_returns_list():
    """GET /users doit retourner une liste de 20 utilisateurs."""
    response = client.get("/users")
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)
    assert len(data) == 20
    # Vérifie la structure du premier élément
    first = data[0]
    assert "id" in first
    assert "name" in first
    assert "email" in first
    assert "created_at" in first


def test_user_detail_valid_id():
    """GET /users/1 doit retourner l'utilisateur avec id=1."""
    response = client.get("/users/1")
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == 1
    assert "name" in data
    assert "email" in data


def test_user_detail_invalid_id():
    """GET /users/9999 doit retourner 404 pour un ID inexistant."""
    response = client.get("/users/9999")
    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()


def test_checkout_valid_payload():
    """POST /checkout avec un payload valide doit retourner 200 et un order_id."""
    products_res = client.get("/products")
    assert products_res.status_code == 200
    products = products_res.json()
    product_with_stock = next((p for p in products if p.get("stock", 0) > 0), None)
    if product_with_stock:
        prod_id = product_with_stock["id"]
    else:
        prod_id = 1

    payload = {"user_id": 1, "product_id": prod_id, "quantity": 1}
    response = client.post("/checkout", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert "order_id" in data
    assert data["user_id"] == 1
    assert data["product_id"] == prod_id
    assert data["quantity"] == 1
    assert data["total_price"] > 0



def test_checkout_missing_fields():
    """POST /checkout sans champ obligatoire doit retourner 422 (validation Pydantic)."""
    # Payload incomplet : pas de quantity
    response = client.post("/checkout", json={"user_id": 1, "product_id": 1})
    assert response.status_code == 422


def test_openapi_schema_accessible():
    """GET /openapi.json doit retourner le schéma OpenAPI valide."""
    response = client.get("/openapi.json")
    assert response.status_code == 200
    schema = response.json()
    assert "openapi" in schema
    assert "paths" in schema
    # Vérifie que les routes principales sont déclarées
    assert "/health" in schema["paths"]
    assert "/users" in schema["paths"]
    assert "/products" in schema["paths"]
    assert "/checkout" in schema["paths"]
    assert "/orders" in schema["paths"]
    # Note: les WebSocket routes ne sont pas exposées dans OpenAPI.


def test_websocket_metrics_stream():
    """WS /ws/metrics doit renvoyer un message JSON de métriques en temps réel."""
    with client.websocket_connect("/ws/metrics") as websocket:
        data = websocket.receive_json()
        assert isinstance(data, dict)
        assert "summary" in data
        assert "gql_summary" in data
        assert "updated_at" in data
