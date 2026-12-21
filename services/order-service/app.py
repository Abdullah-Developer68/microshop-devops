"""Order Service - places and lists customer orders.

Depends on the Product Service (over HTTP, via the Kubernetes Service DNS name)
to validate the product and reserve stock, then persists the order in PostgreSQL.
"""
import os
import time

import requests
from flask import Flask, jsonify, request
from prometheus_flask_exporter import PrometheusMetrics

import db

PRODUCT_SERVICE_URL = os.getenv("PRODUCT_SERVICE_URL", "http://product-service:5001")

app = Flask(__name__)
metrics = PrometheusMetrics(app, group_by="endpoint")
metrics.info("app_info", "Order service info", service="order-service",
             version=os.getenv("APP_VERSION", "dev"))


@app.get("/health")
@metrics.do_not_track()
def health():
    return jsonify(status="UP", service="order-service")


@app.get("/ready")
@metrics.do_not_track()
def ready():
    try:
        db.ping()
        return jsonify(status="READY")
    except Exception as exc:  # pragma: no cover
        return jsonify(status="NOT_READY", error=str(exc)), 503


@app.get("/orders")
def list_orders():
    return jsonify(db.list_orders())


@app.post("/orders")
def create_order():
    data = request.get_json(silent=True) or {}
    customer = (data.get("customer") or "").strip()
    try:
        product_id = int(data.get("product_id"))
        quantity = int(data.get("quantity"))
    except (TypeError, ValueError):
        return jsonify(error="product_id and quantity must be integers"), 400
    if not customer or quantity <= 0:
        return jsonify(error="customer is required and quantity must be > 0"), 400

    # Inter-service call: reserve stock in the product service
    try:
        resp = requests.post(
            f"{PRODUCT_SERVICE_URL}/products/{product_id}/reserve",
            json={"quantity": quantity},
            timeout=5,
        )
    except requests.RequestException as exc:
        return jsonify(error=f"product service unavailable: {exc}"), 503

    if resp.status_code != 200:
        body = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {}
        return jsonify(error=body.get("error", "could not reserve stock")), resp.status_code

    product = resp.json()
    total = round(product["price"] * quantity, 2)
    order = db.create_order(customer, product_id, product["name"], quantity, total)
    return jsonify(order), 201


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
    app.run(host="0.0.0.0", port=5002)
