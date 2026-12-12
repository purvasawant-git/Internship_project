from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import AdminRole, AdminUser, Branch
from apps.accounts.security import hash_password
from apps.categories.models import RideCategory
from apps.drivers.models import Driver


class DriverManagementAndIsolationTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.b1 = Branch.objects.create(name="Mumbai")
        self.b2 = Branch.objects.create(name="Pune")
        self.cat1 = RideCategory.objects.create(name="Corp Mumbai", branch=self.b1, reporting_from="08:00")
        self.cat2 = RideCategory.objects.create(name="Corp Pune", branch=self.b2, reporting_from="09:00")
        self.branch_admin = AdminUser.objects.create(
            name="MumbaiAdmin",
            email="m@autoriders.in",
            password_hash=hash_password("Admin@123"),
            role=AdminRole.BRANCH_ADMIN,
            branch=self.b1,
            permissions={"can_view_drivers": True, "can_edit_drivers": True},
        )

    def _auth_admin(self):
        res = self.client.post("/v1/admin/auth/login", {"email": "m@autoriders.in", "password": "Admin@123"}, format="json")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.json()['access_token']}")

    def test_create_driver_with_hr_fields_and_block_cross_branch_category(self):
        self._auth_admin()
        res = self.client.post(
            "/v1/admin/drivers",
            {
                "name": "Suresh",
                "mobile": "+919876543211",
                "branch_id": self.b1.id,
                "ride_category_id": self.cat1.id,
                "emp_code": "EMP-001",
                "pan_number": "ABCDE1234F",
                "bank_account_no": "123456789012",
                "custom_reporting_from": "07:30",
            },
            format="json",
        )
        self.assertEqual(res.status_code, 201)
        drv = res.json()
        self.assertEqual(drv["pan_number"], "ABCDE1234F")
        self.assertEqual(drv["reporting_from"], "07:30")

        # Branch admin cannot reassign driver to Pune category
        res_bad = self.client.patch(
            f"/v1/admin/drivers/{drv['id']}",
            {"ride_category_id": self.cat2.id},
            format="json",
        )
        self.assertEqual(res_bad.status_code, 403)

    def test_driver_cannot_switch_branch_via_default_category(self):
        drv = Driver.objects.create(
            name="Ramesh",
            mobile="9876543210",
            password_hash=hash_password("Driver@123"),
            branch=self.b1,
            category=self.cat1,
            must_change_password=False,
        )
        res = self.client.post("/v1/auth/login", {"mobile": "9876543210", "password": "Driver@123"}, format="json")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.json()['access_token']}")

        # Try picking Pune category -> 403
        res_bad = self.client.patch("/v1/auth/default-category", {"default_category": "Corp Pune"}, format="json")
        self.assertEqual(res_bad.status_code, 403)
        drv.refresh_from_db()
        self.assertEqual(drv.branch_id, self.b1.id)
