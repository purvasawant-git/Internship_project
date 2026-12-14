from django.contrib.auth.models import Group
from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import AdminBranchScope, AdminCategoryScope, AdminProfile, Branch, User, UserType
from apps.categories.models import RideCategory
from apps.core.crypto import encrypt_sensitive_field
from apps.drivers.models import Driver, EmployeeProfile


class DriverAuthAndExportStrippingTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.b1 = Branch.objects.create(name="Mumbai", state="Maharashtra")
        self.cat = RideCategory.objects.create(name="Corporate", branch=self.b1)

        self.ba = User.objects.create_user(username="ba@autoriders.in", email="ba@autoriders.in", password="Password@123", user_type=UserType.ADMIN)
        self.ba.groups.add(Group.objects.get(name="branch_admin"))
        ba_prof = AdminProfile.objects.create(user=self.ba, name="BA", branch=self.b1)
        AdminBranchScope.objects.create(admin_profile=ba_prof, branch=self.b1)
        AdminCategoryScope.objects.create(admin_profile=ba_prof, ride_category=self.cat)

        self.pm = User.objects.create_user(username="pm@autoriders.in", email="pm@autoriders.in", password="Password@123", user_type=UserType.ADMIN)
        self.pm.groups.add(Group.objects.get(name="payroll_manager"))
        pm_prof = AdminProfile.objects.create(user=self.pm, name="PM", branch=self.b1)
        AdminBranchScope.objects.create(admin_profile=pm_prof, branch=self.b1)
        AdminCategoryScope.objects.create(admin_profile=pm_prof, ride_category=self.cat)

        drv_user = User.objects.create_user(username="9988776655", mobile="9988776655", password="Driver@123", user_type=UserType.DRIVER)
        self.drv = Driver.objects.create(user=drv_user, name="Suresh", mobile="9988776655", branch=self.b1, ride_category=self.cat)
        EmployeeProfile.objects.create(driver=self.drv, pan_number_enc=encrypt_sensitive_field("ZZZZZ9999Z"))

    def test_driver_simplejwt_login_refresh_logout_and_export_stripping(self):
        # Driver SimpleJWT flow
        res = self.client.post("/v1/auth/login", {"mobile": "9988776655", "password": "Driver@123"}, format="json")
        self.assertEqual(res.status_code, 200)
        refresh = res.json()["refresh_token"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.json()['access_token']}")
        self.assertEqual(self.client.get("/v1/auth/me").status_code, 200)
        self.assertEqual(self.client.post("/v1/auth/logout", {"refresh_token": refresh}, format="json").status_code, 200)
        self.assertEqual(self.client.post("/v1/auth/refresh", {"refresh": refresh}, format="json").status_code, 401)

        # Admin export stripping
        ba_res = self.client.post("/v1/admin/auth/login", {"email": "ba@autoriders.in", "password": "Password@123"}, format="json")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {ba_res.json()['access_token']}")
        self.assertNotIn("ZZZZZ9999Z", self.client.get("/v1/admin/drivers/export").content.decode())

        pm_res = self.client.post("/v1/admin/auth/login", {"email": "pm@autoriders.in", "password": "Password@123"}, format="json")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {pm_res.json()['access_token']}")
        self.assertIn("ZZZZZ9999Z", self.client.get("/v1/admin/drivers/export").content.decode())
