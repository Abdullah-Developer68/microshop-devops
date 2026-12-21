"""Locust workload for MicroShop.

Simulated shoppers browse the catalogue (frontend -> product-service), view
orders (frontend -> order-service) and place orders (frontend -> order-service
-> product-service -> PostgreSQL).

LOAD_PROFILE selects the workload:
  normal : constant 10 users                       (baseline)
  high   : constant HIGH_USERS users (default 60)   (increased workload)
  step   : gradually increasing 5 -> 20 -> 40 -> 60 users, then back to 5
"""
import os
import random

from locust import HttpUser, LoadTestShape, between, task

PROFILE = os.getenv("LOAD_PROFILE", "step")
STAGE_SECONDS = int(os.getenv("STAGE_SECONDS", "90"))


class Shopper(HttpUser):
    wait_time = between(0.5, 1.5)

    @task(6)
    def browse_catalogue(self):
        self.client.get("/", name="GET / (catalogue)")

    @task(2)
    def view_orders(self):
        self.client.get("/orders", name="GET /orders")

    @task(1)
    def place_order(self):
        self.client.post(
            "/order",
            data={"customer": f"locust-{random.randint(1, 9999)}",
                  "product_id": random.choice([1, 2, 4, 5]), "quantity": 1},
            name="POST /order",
            allow_redirects=False,
        )


class WorkloadShape(LoadTestShape):
    """Defines user count over time for the selected profile."""

    def __init__(self):
        super().__init__()
        high = int(os.getenv("HIGH_USERS", "60"))
        duration = int(os.getenv("DURATION_SECONDS", "240"))
        if PROFILE == "normal":
            self.stages = [(duration, 10)]
        elif PROFILE == "high":
            self.stages = [(duration, high)]
        else:  # step: gradual increase then cool-down
            self.stages = []
            t = 0
            for users in (5, 20, 40, 60, 5):
                t += STAGE_SECONDS
                self.stages.append((t, users))

    def tick(self):
        run_time = self.get_run_time()
        for end, users in self.stages:
            if run_time < end:
                return users, max(users, 5)
        return None
