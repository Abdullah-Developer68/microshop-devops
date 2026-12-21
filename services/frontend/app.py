"""Frontend (Web UI) - server-rendered storefront.

Talks to the Product Service and Order Service over HTTP using their
Kubernetes Service names; it holds no data of its own.
"""
import os
import socket

import requests
from flask import Flask, flash, jsonify, redirect, render_template, request, url_for
from prometheus_flask_exporter import PrometheusMetrics

PRODUCT_SERVICE_URL = os.getenv("PRODUCT_SERVICE_URL", "http://product-service:5001")
ORDER_SERVICE_URL = os.getenv("ORDER_SERVICE_URL", "http://order-service:5002")
APP_VERSION = os.getenv("APP_VERSION", "dev")
TIMEOUT = 5

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "microshop-dev-secret")
metrics = PrometheusMetrics(app, group_by="endpoint")
metrics.info("app_info", "Frontend info", service="frontend", version=APP_VERSION)


@app.context_processor
def inject_globals():
    return {"app_version": APP_VERSION, "pod_name": socket.gethostname()}


@app.get("/health")
@metrics.do_not_track()
def health():
    return jsonify(status="UP", service="frontend", version=APP_VERSION)


@app.get("/")
def index():
    error = None
    products = []
    try:
        resp = requests.get(f"{PRODUCT_SERVICE_URL}/products", timeout=TIMEOUT)
        resp.raise_for_status()
        products = resp.json()
        for p in products:
            q = requests.get(f"{PRODUCT_SERVICE_URL}/products/{p['id']}/price-quote",
                             params={"qty": 10}, timeout=TIMEOUT)
            p["bulk_price"] = q.json()["quote"] if q.ok else None
    except requests.RequestException as exc:
        error = f"Product service unavailable: {exc}"
    return render_template("index.html", products=products, error=error)


@app.post("/order")
def place_order():
    payload = {
        "customer": request.form.get("customer", ""),
        "product_id": request.form.get("product_id", ""),
        "quantity": request.form.get("quantity", ""),
    }
    try:
        resp = requests.post(f"{ORDER_SERVICE_URL}/orders", json=payload, timeout=TIMEOUT)
    except requests.RequestException as exc:
        flash(f"Order service unavailable: {exc}", "error")
        return redirect(url_for("index"))
    if resp.status_code == 201:
        order = resp.json()
        flash(f"Order #{order['id']} placed: {order['quantity']} x {order['product_name']} "
              f"(total ${order['total']:.2f})", "success")
        return redirect(url_for("orders"))
    flash(f"Order failed: {resp.json().get('error', 'unknown error')}", "error")
    return redirect(url_for("index"))


@app.get("/orders")
def orders():
    error = None
    data = []
    try:
        resp = requests.get(f"{ORDER_SERVICE_URL}/orders", timeout=TIMEOUT)
        resp.raise_for_status()
        data = resp.json()
    except requests.RequestException as exc:
        error = f"Order service unavailable: {exc}"
    return render_template("orders.html", orders=data, error=error)


@app.route("/products/new", methods=["GET", "POST"])
def new_product():
    if request.method == "POST":
        payload = {
            "name": request.form.get("name", ""),
            "price": request.form.get("price", ""),
            "stock": request.form.get("stock", ""),
        }
        try:
            resp = requests.post(f"{PRODUCT_SERVICE_URL}/products", json=payload, timeout=TIMEOUT)
        except requests.RequestException as exc:
            flash(f"Product service unavailable: {exc}", "error")
            return redirect(url_for("new_product"))
        if resp.status_code == 201:
            flash(f"Product '{resp.json()['name']}' added", "success")
            return redirect(url_for("index"))
        flash(f"Could not add product: {resp.json().get('error')}", "error")
    return render_template("new_product.html")


if __name__ == "__main__":  # pragma: no cover
    app.run(host="0.0.0.0", port=5000)
