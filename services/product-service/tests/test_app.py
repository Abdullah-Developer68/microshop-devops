"""Unit tests for the product service (database layer is mocked)."""
import os
import sys

import pytest

os.environ["SKIP_DB_INIT"] = "1"
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import app as product_app  # noqa: E402


class FakeDB:
    def __init__(self):
        self.products = {
            1: {"id": 1, "name": "Keyboard", "price": 80.0, "stock": 5},
            2: {"id": 2, "name": "Mouse", "price": 20.0, "stock": 0},
        }

    def list_products(self):
        return list(self.products.values())

    def get_product(self, pid):
        return self.products.get(pid)

    def create_product(self, name, price, stock):
        pid = max(self.products) + 1
        self.products[pid] = {"id": pid, "name": name, "price": price, "stock": stock}
        return self.products[pid]

    def reserve_stock(self, pid, qty):
        p = self.products[pid]
        if p["stock"] < qty:
            return None
        p["stock"] -= qty
        return p


@pytest.fixture
def client(monkeypatch):
    fake = FakeDB()
    for name in ("list_products", "get_product", "create_product", "reserve_stock"):
        monkeypatch.setattr(product_app.db, name, getattr(fake, name))
    product_app.app.config["TESTING"] = True
    with product_app.app.test_client() as c:
        yield c


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.get_json()["status"] == "UP"


def test_list_products(client):
    r = client.get("/products")
    assert r.status_code == 200
    assert [p["name"] for p in r.get_json()] == ["Keyboard", "Mouse"]


def test_get_product_not_found(client):
    assert client.get("/products/99").status_code == 404


def test_create_product(client):
    r = client.post("/products", json={"name": "Webcam", "price": 45.5, "stock": 10})
    assert r.status_code == 201
    assert r.get_json()["id"] == 3


@pytest.mark.parametrize("payload", [
    {"name": "", "price": 10, "stock": 1},
    {"name": "X", "price": -1, "stock": 1},
    {"name": "X", "price": "abc", "stock": 1},
])
def test_create_product_validation(client, payload):
    assert client.post("/products", json=payload).status_code == 400


def test_reserve_stock_success(client):
    r = client.post("/products/1/reserve", json={"quantity": 2})
    assert r.status_code == 200
    assert r.get_json()["stock"] == 3


def test_reserve_stock_insufficient(client):
    r = client.post("/products/2/reserve", json={"quantity": 1})
    assert r.status_code == 409
    assert r.get_json()["error"] == "insufficient stock"


def test_reserve_invalid_quantity(client):
    assert client.post("/products/1/reserve", json={"quantity": 0}).status_code == 400


def test_price_quote_bulk_discount():
    full = 10 * 80.0
    assert product_app.compute_quote(80.0, 10) < full
    assert product_app.compute_quote(80.0, 2) == 160.0


def test_metrics_endpoint(client):
    client.get("/products")
    r = client.get("/metrics")
    assert r.status_code == 200
    assert b"flask_http_request_total" in r.data
