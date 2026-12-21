"""Unit tests for the order service (DB and product-service calls are mocked)."""
import os
import sys

import pytest
import requests

os.environ["SKIP_DB_INIT"] = "1"
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import app as order_app  # noqa: E402


class FakeResponse:
    def __init__(self, status, body):
        self.status_code = status
        self._body = body
        self.headers = {"content-type": "application/json"}

    def json(self):
        return self._body


@pytest.fixture
def client(monkeypatch):
    orders = []

    def create_order(customer, product_id, product_name, quantity, total):
        order = {"id": len(orders) + 1, "customer": customer, "product_id": product_id,
                 "product_name": product_name, "quantity": quantity, "total": total,
                 "created_at": "2026-01-01T00:00:00"}
        orders.append(order)
        return order

    monkeypatch.setattr(order_app.db, "create_order", create_order)
    monkeypatch.setattr(order_app.db, "list_orders", lambda: list(reversed(orders)))
    order_app.app.config["TESTING"] = True
    with order_app.app.test_client() as c:
        yield c


def test_health(client):
    assert client.get("/health").get_json()["service"] == "order-service"


def test_create_order_success(client, monkeypatch):
    calls = {}

    def fake_post(url, json, timeout):
        calls["url"] = url
        return FakeResponse(200, {"id": 1, "name": "Keyboard", "price": 80.0, "stock": 3})

    monkeypatch.setattr(order_app.requests, "post", fake_post)
    r = client.post("/orders", json={"customer": "Ali", "product_id": 1, "quantity": 2})
    assert r.status_code == 201
    body = r.get_json()
    assert body["total"] == 160.0
    assert body["product_name"] == "Keyboard"
    assert calls["url"].endswith("/products/1/reserve")
    assert len(client.get("/orders").get_json()) == 1


def test_create_order_out_of_stock(client, monkeypatch):
    monkeypatch.setattr(order_app.requests, "post",
                        lambda *a, **k: FakeResponse(409, {"error": "insufficient stock"}))
    r = client.post("/orders", json={"customer": "Ali", "product_id": 1, "quantity": 99})
    assert r.status_code == 409
    assert r.get_json()["error"] == "insufficient stock"


def test_create_order_product_service_down(client, monkeypatch):
    def boom(*a, **k):
        raise requests.ConnectionError("connection refused")

    monkeypatch.setattr(order_app.requests, "post", boom)
    r = client.post("/orders", json={"customer": "Ali", "product_id": 1, "quantity": 1})
    assert r.status_code == 503


@pytest.mark.parametrize("payload", [
    {"customer": "", "product_id": 1, "quantity": 1},
    {"customer": "Ali", "product_id": "x", "quantity": 1},
    {"customer": "Ali", "product_id": 1, "quantity": 0},
])
def test_create_order_validation(client, payload):
    assert client.post("/orders", json=payload).status_code == 400
