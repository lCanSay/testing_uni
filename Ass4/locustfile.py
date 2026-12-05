import random

from locust import HttpUser, between, task


class ShopUser(HttpUser):
    # Think time between requests: uniform 0.5-1.5 s, mean 1.0 s.
    wait_time = between(0.5, 1.5)

    def _get(self, url, name):
        with self.client.get(url, name=name, catch_response=True) as resp:
            if resp.status_code != 200:
                resp.failure(f"status {resp.status_code}")
                return
            try:
                data = resp.json()
            except ValueError:
                resp.failure("body is not JSON")
                return
            if data.get("ok") is not True:
                resp.failure('"ok" is not true')
            else:
                resp.success()

    @task(6)
    def list_items(self):
        self._get("/items", "GET /items")

    @task(3)
    def get_item(self):
        self._get(f"/items/{random.randint(1, 1000)}", "GET /items/[id]")

    @task(1)
    def checkout(self):
        self._get("/checkout", "GET /checkout")
