"""PostgreSQL data access for the order service."""
import os

import psycopg2
import psycopg2.extras


def _conn():
    return psycopg2.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", "5432")),
        dbname=os.getenv("DB_NAME", "microshop"),
        user=os.getenv("DB_USER", "microshop"),
        password=os.getenv("DB_PASSWORD", "microshop"),
        connect_timeout=3,
    )


def _row(row):
    return {
        "id": row["id"],
        "customer": row["customer"],
        "product_id": row["product_id"],
        "product_name": row["product_name"],
        "quantity": row["quantity"],
        "total": float(row["total"]),
        "created_at": row["created_at"].isoformat(),
    }


def init_schema():
    with _conn() as conn, conn.cursor() as cur:
        cur.execute(
            """CREATE TABLE IF NOT EXISTS orders (
                   id SERIAL PRIMARY KEY,
                   customer VARCHAR(120) NOT NULL,
                   product_id INTEGER NOT NULL,
                   product_name VARCHAR(120) NOT NULL,
                   quantity INTEGER NOT NULL CHECK (quantity > 0),
                   total NUMERIC(12,2) NOT NULL,
                   created_at TIMESTAMP NOT NULL DEFAULT NOW()
               )"""
        )


def ping():
    with _conn() as conn, conn.cursor() as cur:
        cur.execute("SELECT 1")


def list_orders(limit=50):
    with _conn() as conn, conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
        cur.execute("SELECT * FROM orders ORDER BY id DESC LIMIT %s", (limit,))
        return [_row(r) for r in cur.fetchall()]


def create_order(customer, product_id, product_name, quantity, total):
    with _conn() as conn, conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
        cur.execute(
            "INSERT INTO orders (customer, product_id, product_name, quantity, total) "
            "VALUES (%s, %s, %s, %s, %s) RETURNING *",
            (customer, product_id, product_name, quantity, total),
        )
        return _row(cur.fetchone())
