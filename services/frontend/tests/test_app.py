"""Unit tests for the frontend (downstream services are mocked)."""
import os
import sys

import pytest
import requests

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import app as fe  # noqa: E402

PRODUCTS = [{"id": 1, "name": "Keyboard", "price": 80.0, "stock": 5}]


class FakeResponse:
    def __init__(self, status, body):
        self.status_code = status
        self._body = body
        self.ok = 200 <= status < 300

    def json(self):
        return self._body

    def raise_for_status(self):
        if not self.ok:
            raise requests.HTTPError(str(self.status_code))


def fake_get(url, params=None, timeout=None):
    if url.endswith("/products"):
        return FakeResponse(200, [dict(p) for p in PRODUCTS])
    if "/price-quote" in url:
        return FakeResponse(200, {"quote": 720.0})
    if url.endswith("/orders"):
        return FakeResponse(200, [{"id": 7, "customer": "Sara", "product_name": "Keyboard",
                                   "quantity": 1, "total": 80.0, "created_at": "2026-01-01T10:00:00"}])
    return FakeResponse(404, {})


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(fe.requests, "get", fake_get)
    fe.app.config["TESTING"] = True
    with fe.app.test_client() as c:
        yield c


def test_health(client):
    assert client.get("/health").get_json()["status"] == "UP"


def test_index_lists_products_with_bulk_price(client):
    html = client.get("/").get_data(as_text=True)
    assert "Keyboard" in html
    assert "$720.00" in html


def test_index_shows_error_when_product_service_down(client, monkeypatch):
    def boom(*a, **k):
        raise requests.ConnectionError("refused")

    monkeypatch.setattr(fe.requests, "get", boom)
    html = client.get("/").get_data(as_text=True)
    assert "Product service unavailable" in html


def test_orders_page(client):
    html = client.get("/orders").get_data(as_text=True)
    assert "Sara" in html


def test_place_order_success_redirects_to_orders(client, monkeypatch):
    monkeypatch.setattr(fe.requests, "post", lambda *a, **k: FakeResponse(
        201, {"id": 8, "quantity": 2, "product_name": "Keyboard", "total": 160.0}))
    r = client.post("/order", data={"customer": "Ali", "product_id": "1", "quantity": "2"})
    assert r.status_code == 302
    assert r.headers["Location"].endswith("/orders")


def test_place_order_failure_flashes_error(client, monkeypatch):
    monkeypatch.setattr(fe.requests, "post", lambda *a, **k: FakeResponse(409, {"error": "insufficient stock"}))
    r = client.post("/order", data={"customer": "Ali", "product_id": "1", "quantity": "99"},
                    follow_redirects=True)
    assert "insufficient stock" in r.get_data(as_text=True)


def test_add_product_form_renders(client):
    assert "Add a product" in client.get("/products/new").get_data(as_text=True)
