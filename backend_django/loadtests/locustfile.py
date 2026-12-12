import os
from locust import HttpUser, between, task


class AdminPortalUser(HttpUser):
    weight = 10
    wait_time = between(0.2, 0.8)

    def on_start(self):
        token = os.getenv("ADMIN_TOKEN", "")
        self.headers = {"Authorization": f"Bearer {token}"} if token else {}

    @task(5)
    def view_attendance_grid(self):
        self.client.get("/v1/admin/attendance?month=2026-12&page=1&limit=25", headers=self.headers)

    @task(3)
    def view_shifts(self):
        self.client.get("/v1/admin/shifts?page=1&limit=50", headers=self.headers)

    @task(2)
    def view_payroll_runs(self):
        self.client.get("/v1/admin/payroll/runs", headers=self.headers)


class DriverMobileUser(HttpUser):
    weight = 3
    wait_time = between(0.5, 1.5)

    def on_start(self):
        token = os.getenv("DRIVER_TOKEN", "")
        self.headers = {"Authorization": f"Bearer {token}"} if token else {}

    @task(6)
    def today_attendance(self):
        self.client.get("/v1/attendance/today", headers=self.headers)

    @task(2)
    def attendance_history(self):
        self.client.get("/v1/attendance/history?limit=50", headers=self.headers)
