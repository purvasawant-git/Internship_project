from decimal import Decimal
from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import AdminRole, AdminUser, Branch
from apps.accounts.security import hash_password
from apps.categories.models import RideCategory


class FlexibleCategoryTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.b1 = Branch.objects.create(name="Mumbai")
        self.b2 = Branch.objects.create(name="Delhi")
        self.super_admin = AdminUser.objects.create(
            name="Super",
            email="super@autoriders.in",
            password_hash=hash_password("Super@123"),
            role=AdminRole.SUPER_ADMIN,
        )
        res = self.client.post("/v1/admin/auth/login", {"email": "super@autoriders.in", "password": "Super@123"}, format="json")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.json()['access_token']}")

    def test_custom_type_multi_branch_and_global_categories(self):
        # Create custom type without forced STR- prefix
        res = self.client.post(
            "/v1/admin/categories",
            {
                "name": "VIP Chauffeur",
                "type": "Luxury",
                "branch_ids": [self.b1.id, self.b2.id],
                "working_hours_display": "9 h 30 m",
            },
            format="json",
        )
        self.assertEqual(res.status_code, 201)
        data = res.json()
        self.assertEqual(data["name"], "VIP Chauffeur")
        self.assertEqual(data["type"], "Luxury")
        self.assertEqual(data["duty_hours"], 9.5)

        # Global category
        res_g = self.client.post(
            "/v1/admin/categories",
            {"name": "All-India Highway", "type": "Highway", "is_global": True},
            format="json",
        )
        self.assertEqual(res_g.status_code, 201)

        # Public /v1/categories?branch_id=b1 returns both
        pub = self.client.get(f"/v1/categories?branch_id={self.b1.id}")
        self.assertEqual(pub.status_code, 200)
        names = [c["name"] for c in pub.json()]
        self.assertIn("VIP Chauffeur", names)
        self.assertIn("All-India Highway", names)
