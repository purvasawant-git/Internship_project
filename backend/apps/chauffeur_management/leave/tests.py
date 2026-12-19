from datetime import date
from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import AdminRole, AdminUser, Branch
from apps.accounts.security import hash_password
from apps.chauffeur_management.attendance.models import AttendanceMaster
from apps.categories.models import RideCategory
from apps.drivers.models import Driver


class CrossTabFeatureIntegrationTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.b1 = Branch.objects.create(name="Mumbai")
        self.cat = RideCategory.objects.create(name="Corporate", branch=self.b1)
        self.driver = Driver.objects.create(
            name="Ramesh",
            mobile="9876543210",
            password_hash=hash_password("Driver@123"),
            branch=self.b1,
            category=self.cat,
            ride_category=self.cat.name,
            must_change_password=False,
        )
        self.admin = AdminUser.objects.create(
            name="Super",
            email="super@autoriders.in",
            password_hash=hash_password("Super@123"),
            role=AdminRole.SUPER_ADMIN,
        )
        res = self.client.post("/v1/admin/auth/login", {"email": "super@autoriders.in", "password": "Super@123"}, format="json")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.json()['access_token']}")

    def test_leave_grant_auto_syncs_attendance_and_dashboard_live_endpoints(self):
        # 1. Grant leave -> signal automatically creates/updates AttendanceMaster(status="absent", covered_by_leave=True)
        d = date(2026, 12, 10).isoformat()
        res_grant = self.client.post(
            "/v1/admin/leaves/grant",
            {"driver_ids": [self.driver.id], "from_date": d, "to_date": d, "leave_type": "casual"},
            format="json",
        )
        self.assertEqual(res_grant.status_code, 201)
        att = AttendanceMaster.objects.get(driver=self.driver, date=d)
        self.assertEqual(att.status, "absent")
        self.assertTrue(att.covered_by_leave)

        # 2. Category rename -> signal automatically updates Driver.ride_category
        self.cat.name = "VIP Corporate"
        self.cat.save()
        self.driver.refresh_from_db()
        self.assertEqual(self.driver.ride_category, "VIP Corporate")

        # 3. Live, Dashboard Analytics, Who Is In, Leave Calendar & Employee Leave endpoints all respond 200
        self.assertEqual(self.client.get("/v1/admin/live/drivers").status_code, 200)
        self.assertEqual(self.client.get("/v1/admin/dashboard/analytics").status_code, 200)
        self.assertEqual(self.client.get("/v1/admin/attendance/who-is-in").status_code, 200)
        self.assertEqual(self.client.get("/v1/admin/leaves/calendar?month=2026-12").status_code, 200)
        self.assertEqual(self.client.get(f"/v1/admin/leaves/employee/{self.driver.id}").status_code, 200)
