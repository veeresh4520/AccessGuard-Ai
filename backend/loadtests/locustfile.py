"""Controlled synthetic Locust load test for AccessGuard AI local staging."""

from locust import HttpUser, between, task


class AccessGuardUser(HttpUser):
    wait_time = between(0.5, 1.5)

    @task(5)
    def health_live(self):
        self.client.get("/health/live")

    @task(3)
    def system_status(self):
        self.client.get("/api/v1/system/status")

    @task(1)
    def health_ready(self):
        self.client.get("/health/ready")
