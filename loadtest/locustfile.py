"""Load test for objective O4: p95 latency of at most 2 s with 10 concurrent clients (WP9.3).

    uv sync --extra load
    uv run locust -f loadtest/locustfile.py --host http://localhost:8000 \
        --users 10 --spawn-rate 10 --run-time 2m --headless --csv reports/load

Then read the 95% column of reports/load_stats.csv for GET /api/recommendations.
"""

import random
import uuid

from locust import HttpUser, between, task


class Reader(HttpUser):
    wait_time = between(0.5, 2.0)

    def on_start(self) -> None:
        name = f"load-{uuid.uuid4().hex[:10]}"
        r = self.client.post(
            "/api/auth/register", json={"username": name, "password": "load-test-pw"}
        )
        self.client.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
        books = self.client.get("/api/books", params={"limit": 40}).json()
        self.book_ids = [b["id"] for b in books]
        for bid in random.sample(self.book_ids, k=min(3, len(self.book_ids))):
            self.client.put(
                f"/api/shelf/{bid}", json={"status": "read", "rating": 5}, name="/api/shelf/[id]"
            )
            self.client.post(
                f"/api/books/{bid}/notes",
                json={"text": "load test note about pacing and characters"},
                name="/api/books/[id]/notes",
            )

    @task(5)
    def recommendations(self) -> None:
        self.client.get("/api/recommendations", params={"system": "H2"})

    @task(1)
    def recommendations_without_notes(self) -> None:
        self.client.get("/api/recommendations", params={"system": "H1", "use_notes": "false"})

    @task(2)
    def shelf(self) -> None:
        self.client.get("/api/shelf")

    @task(1)
    def book_page(self) -> None:
        bid = random.choice(self.book_ids)
        self.client.get(f"/api/books/{bid}", name="/api/books/[id]")
        self.client.get(f"/api/books/{bid}/notes", name="/api/books/[id]/notes")
