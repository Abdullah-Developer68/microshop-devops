"""PostgreSQL data access for the product service."""
import os
import threading
from contextlib import contextmanager

import psycopg2
import psycopg2.extras
from psycopg2 import pool

SEED_PRODUCTS = [
    ("Mechanical Keyboard", 79.99, 50),
    ("Wireless Mouse", 24.50, 120),
    ("27-inch Monitor", 229.00, 30),
    ("USB-C Hub", 39.90, 80),
    ("Noise Cancelling Headphones", 149.00, 40),
]


_pool = None
_pool_lock = threading.Lock()


def _get_pool():
    """One ThreadedConnectionPool per process (gunicorn worker) - reuses PostgreSQL connections.

    Corrective action: the first version opened a new connection for every query, which made
    PostgreSQL fork a backend per request and dominated CPU under load.
    """
    global _pool
    if _pool is None:
        with _pool_lock:
            if _pool is None:
                _pool = pool.ThreadedConnectionPool(
                    minconn=1,
                    maxconn=int(os.getenv("DB_POOL_MAX", "8")),
                    host=os.getenv("DB_HOST", "localhost"),
                    port=int(os.getenv("DB_PORT", "5432")),
                    dbname=os.getenv("DB_NAME", "microshop"),
                    user=os.getenv("DB_USER", "microshop"),
                    password=os.getenv("DB_PASSWORD", "microshop"),
                    connect_timeout=3,
                )
    return _pool


@contextmanager
def _conn():
    """Borrow a pooled connection for one transaction (commit on success, rollback on error)."""
    db_pool = _get_pool()
    conn = db_pool.getconn()
    broken = False
    try:
        with conn:
            yield conn
    except (psycopg2.OperationalError, psycopg2.InterfaceError):
        broken = True
        raise
    finally:
        db_pool.putconn(conn, close=broken or bool(conn.closed))


def _row(row):
    if row is None:
        return None
    return {"id": row["id"], "name": row["name"], "price": float(row["price"]), "stock": row["stock"]}


def init_schema():
    with _conn() as conn, conn.cursor() as cur:
        cur.execute(
            """CREATE TABLE IF NOT EXISTS products (
                   id SERIAL PRIMARY KEY,
                   name VARCHAR(120) NOT NULL,
                   price NUMERIC(10,2) NOT NULL CHECK (price > 0),
                   stock INTEGER NOT NULL CHECK (stock >= 0)
               )"""
        )
        cur.execute("SELECT COUNT(*) FROM products")
        if cur.fetchone()[0] == 0:
            cur.executemany("INSERT INTO products (name, price, stock) VALUES (%s, %s, %s)", SEED_PRODUCTS)


def ping():
    with _conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT 1")


def list_products():
    with _conn() as conn, conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
        cur.execute("SELECT id, name, price, stock FROM products ORDER BY id")
        return [_row(r) for r in cur.fetchall()]


def get_product(product_id):
    with _conn() as conn, conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
        cur.execute("SELECT id, name, price, stock FROM products WHERE id = %s", (product_id,))
        return _row(cur.fetchone())


def create_product(name, price, stock):
    with _conn() as conn, conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
        cur.execute(
            "INSERT INTO products (name, price, stock) VALUES (%s, %s, %s) RETURNING id, name, price, stock",
            (name, price, stock),
        )
        return _row(cur.fetchone())


def reserve_stock(product_id, quantity):
    """Decrement stock atomically; returns the updated product or None if not enough stock."""
    with _conn() as conn, conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
        cur.execute(
            "UPDATE products SET stock = stock - %s WHERE id = %s AND stock >= %s "
            "RETURNING id, name, price, stock",
            (quantity, product_id, quantity),
        )
        return _row(cur.fetchone())
