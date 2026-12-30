from decimal import Decimal
from django.contrib.auth.models import Group
from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import AdminProfile, Branch, User, UserType
from apps.categories.models import RideCategory


class FlexibleCategoryTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.b1 = Branch.objects.create(name="Mumbai")
        self.b2 = Branch.objects.create(name="Delhi")
        self.super_admin = User.objects.create_user(
            username="super@autoriders.in",
            email="super@autoriders.in",
            password="Super@123",
            user_type=UserType.ADMIN,
        )
        self.super_admin.groups.add(Group.objects.get(name="super_admin"))
        AdminProfile.objects.create(user=self.super_admin, name="Super", branch=self.b1)
        res = self.client.post("/v1/admin/auth/login", {"email": "super@autoriders.in", "password": "Super@123"}, format="json")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.json()['access_token']}")

    def test_custom_type_and_str_categories(self):
        # Create custom type without forced STR- prefix
        res = self.client.post(
            "/v1/admin/categories",
            {
                "name": "VIP Chauffeur",
                "type": "Luxury",
                "branch_id": self.b1.id,
                "reporting_from": "08:00",
                "working_hours_display": "9 h 30 m",
            },
            format="json",
        )
        self.assertEqual(res.status_code, 201)
        data = res.json()
        self.assertEqual(data["name"], "VIP Chauffeur")
        self.assertEqual(data["type"], "Luxury")
        self.assertEqual(data["duty_hours"], 9.5)
        self.assertEqual(data["reporting_to"], "17:30")

        # Public /v1/categories?branch_id=b1 returns it
        pub = self.client.get(f"/v1/categories?branch_id={self.b1.id}")
        self.assertEqual(pub.status_code, 200)
        names = [c["name"] for c in pub.json()]
        self.assertIn("VIP Chauffeur", names)

    def test_corporate_category_computes_reporting_timings_and_rulebook_uses_them(self):
        from apps.chauffeur_management.attendance.rulebook import resolve_driver_config
        from apps.drivers.models import Driver

        res = self.client.post(
            "/v1/admin/categories",
            {
                "name": "Corporate",
                "type": "Corporate",
                "branch_id": self.b1.id,
                "reporting_from": "09:00",
                "working_hours_display": "9 h 30 m",
            },
            format="json",
        )
        self.assertEqual(res.status_code, 201)
        data = res.json()
        self.assertEqual(data["type"], "Corporate")
        self.assertEqual(data["reporting_from"], "09:00")
        self.assertEqual(data["reporting_to"], "18:30")

        # Update reporting_from and verify reporting_to recalculates
        upd = self.client.put(
            f"/v1/admin/categories/{data['id']}",
            {"reporting_from": "22:00", "working_hours_display": "10 h 0 m"},
            format="json",
        )
        self.assertEqual(upd.status_code, 200)
        upd_data = upd.json()
        self.assertEqual(upd_data["reporting_from"], "22:00")
        self.assertEqual(upd_data["reporting_to"], "08:00")

        # Rulebook resolves reporting_from and reporting_to for Corporate driver
        cat = RideCategory.objects.get(id=data["id"])
        u = User.objects.create_user(
            username="9000011111",
            mobile="9000011111",
            password="Driver@123",
            user_type=UserType.DRIVER,
        )
        drv = Driver.objects.create(user=u, name="Corp Driver", mobile="9000011111", branch=self.b1, ride_category=cat)
        cfg = resolve_driver_config(drv)
        self.assertEqual(cfg["default_shift_start"], "22:00")
        self.assertEqual(cfg["default_shift_end"], "08:00")
        self.assertEqual(cfg["default_duty_hours"], 10.0)
