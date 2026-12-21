"""Product Service - owns the product catalogue and stock levels.

Exposes a small REST API backed by PostgreSQL and publishes Prometheus
metrics (request count / latency) on /metrics.
"""
import os
import time

from flask import Flask, jsonify, request
from prometheus_flask_exporter import PrometheusMetrics

import db

app = Flask(__name__)
metrics = PrometheusMetrics(app, group_by="endpoint")
metrics.info("app_info", "Product service info", service="product-service",
             version=os.getenv("APP_VERSION", "dev"))


@app.get("/health")
@metrics.do_not_track()
def health():
    return jsonify(status="UP", service="product-service")


@app.get("/ready")
@metrics.do_not_track()
def ready():
    try:
        db.ping()
        return jsonify(status="READY")
    except Exception as exc:  # pragma: no cover - exercised in k8s only
        return jsonify(status="NOT_READY", error=str(exc)), 503


@app.get("/products")
def list_products():
    return jsonify(db.list_products())


@app.get("/products/<int:product_id>")
def get_product(product_id):
    product = db.get_product(product_id)
    if product is None:
        return jsonify(error="product not found"), 404
    return jsonify(product)


@app.post("/products")
def create_product():
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    try:
        price = float(data.get("price"))
        stock = int(data.get("stock", 0))
    except (TypeError, ValueError):
        return jsonify(error="price and stock must be numbers"), 400
    if not name or price <= 0 or stock < 0:
        return jsonify(error="name is required, price must be > 0 and stock >= 0"), 400
    return jsonify(db.create_product(name, price, stock)), 201


@app.post("/products/<int:product_id>/reserve")
def reserve_stock(product_id):
    """Called by the order service to atomically take stock for an order."""
    data = request.get_json(silent=True) or {}
    try:
        quantity = int(data.get("quantity", 0))
    except (TypeError, ValueError):
        quantity = 0
    if quantity <= 0:
        return jsonify(error="quantity must be a positive integer"), 400
    product = db.get_product(product_id)
    if product is None:
        return jsonify(error="product not found"), 404
    updated = db.reserve_stock(product_id, quantity)
    if updated is None:
        return jsonify(error="insufficient stock", available=product["stock"]), 409
    return jsonify(updated)


@app.get("/products/<int:product_id>/price-quote")
def price_quote(product_id):
    """Computes a bulk-discount price table (CPU bound, used by the frontend)."""
    product = db.get_product(product_id)
    if product is None:
        return jsonify(error="product not found"), 404
    quantity = max(1, min(int(request.args.get("qty", 1)), 1000))
    return jsonify(product_id=product_id, quote=compute_quote(product["price"], quantity))


def compute_quote(unit_price, quantity, iterations=20000):
    """Tiered discount calculation; deliberately does some numeric work."""
    discount = 0.0
    for i in range(1, iterations):
        discount += (quantity % 7 + 1) / (i * i)
    discount = min(discount / 10, 0.25) if quantity >= 10 else 0.0
    return round(unit_price * quantity * (1 - discount), 2)


def init_with_retry(retries=30, delay=2):
    for attempt in range(1, retries + 1):
        try:
            db.init_schema()
            return
        except Exception as exc:  # pragma: no cover
            print(f"DB not ready ({attempt}/{retries}): {exc}", flush=True)
            time.sleep(delay)
    raise RuntimeError("database unavailable")


if os.getenv("SKIP_DB_INIT") != "1":  # pragma: no cover
    init_with_retry()

if __name__ == "__main__":  # pragma: no cover
    app.run(host="0.0.0.0", port=5001)
