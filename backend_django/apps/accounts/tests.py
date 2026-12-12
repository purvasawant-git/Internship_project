from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import AdminRole, AdminUser, Branch, Permission, Role
from apps.accounts.rbac import can, ensure_default_roles, is_branch_allowed, is_category_allowed
from apps.accounts.security import hash_password
from apps.audit.models import AuditLog
from apps.categories.models import RideCategory
from apps.drivers.models import Driver


class DualAuthAndRBACTests(TestCase):
    def setUp(self):
        ensure_default_roles()
        self.client = APIClient()
        self.b1 = Branch.objects.create(name="Mumbai")
        self.b2 = Branch.objects.create(name="Pune")
        self.cat1 = RideCategory.objects.create(name="Corporate", branch=self.b1)
        self.cat2 = RideCategory.objects.create(name="Night", branch=self.b2)

        self.super_admin = AdminUser.objects.create(
            name="Super",
            email="super@autoriders.in",
            password_hash=hash_password("Super@123"),
            role=AdminRole.SUPER_ADMIN,
        )
        self.branch_admin = AdminUser.objects.create(
            name="BranchAdmin",
            email="mumbai@gmail.com",  # non-corporate email allowed
            password_hash=hash_password("Admin@123"),
            role=AdminRole.BRANCH_ADMIN,
            branch=self.b1,
            permissions={"can_view_attendance": True, "can_export": False},
        )
        self.driver = Driver.objects.create(
            name="Ramesh",
            mobile="9876543210",
            password_hash=hash_password("Driver@123"),
            branch=self.b1,
            category=self.cat1,
            must_change_password=False,
        )

    def test_driver_login_and_logout_revokes_token(self):
        res = self.client.post("/v1/auth/login", {"mobile": "9876543210", "password": "Driver@123"}, format="json")
        self.assertEqual(res.status_code, 200)
        token = res.json()["access_token"]

        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        self.assertEqual(self.client.get("/v1/auth/me").status_code, 200)

        # Logout increments token_version and invalidates cache
        self.assertEqual(self.client.post("/v1/auth/logout").status_code, 200)
        self.assertEqual(self.client.get("/v1/auth/me").status_code, 401)

    def test_admin_login_any_email_and_token_revocation(self):
        res = self.client.post("/v1/admin/auth/login", {"email": "mumbai@gmail.com", "password": "Admin@123"}, format="json")
        self.assertEqual(res.status_code, 200)
        token = res.json()["access_token"]

        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        self.assertEqual(self.client.get("/v1/admin/auth/me").status_code, 200)

        # Password change increments token_version
        res_pw = self.client.post("/v1/admin/auth/change-password", {"old_password": "Admin@123", "new_password": "NewAdmin@123"}, format="json")
        self.assertEqual(res_pw.status_code, 200)
        self.assertEqual(self.client.get("/v1/admin/auth/me").status_code, 401)

    def test_rbac_branch_category_and_export_enforcement(self):
        self.assertTrue(is_branch_allowed(self.branch_admin, self.b1.id))
        self.assertFalse(is_branch_allowed(self.branch_admin, self.b2.id))
        self.assertFalse(can(self.branch_admin, "export", "attendance"))
        self.assertTrue(can(self.branch_admin, "view", "attendance", {"branch_id": self.b1.id}))
        self.assertFalse(can(self.branch_admin, "view", "attendance", {"branch_id": self.b2.id}))

        # Category scoping check
        self.branch_admin.allowed_categories.add(self.cat1)
        self.assertFalse(is_category_allowed(self.branch_admin, None))
        self.assertTrue(is_category_allowed(self.branch_admin, self.cat1.id))
        self.assertFalse(can(self.branch_admin, "view", "attendance", {"branch_id": self.b1.id, "category_id": self.cat2.id}))

    def test_custom_role_and_transfer_ownership(self):
        res = self.client.post("/v1/admin/auth/login", {"email": "super@autoriders.in", "password": "Super@123"}, format="json")
        token = res.json()["access_token"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

        # Create custom role
        res_role = self.client.post(
            "/v1/admin/roles",
            {"name": "Payroll Auditor", "slug": "payroll_auditor", "permissions": ["payroll:view", "attendance:view"]},
            format="json",
        )
        self.assertEqual(res_role.status_code, 201)

        # Transfer ownership
        res_tx = self.client.post("/v1/admin/admins/transfer-ownership", {"target_admin_id": self.branch_admin.id}, format="json")
        self.assertEqual(res_tx.status_code, 200)
        self.super_admin.refresh_from_db()
        self.branch_admin.refresh_from_db()
        self.assertEqual(self.super_admin.role, AdminRole.ADMIN)
        self.assertEqual(self.branch_admin.role, AdminRole.SUPER_ADMIN)


class AdminStatusActionTests(TestCase):
    def setUp(self):
        ensure_default_roles()
        self.client = APIClient()
        self.b1 = Branch.objects.create(name="Mumbai")
        self.b2 = Branch.objects.create(name="Pune")

        self.super_admin = AdminUser.objects.create(
            name="Super",
            email="super@autoriders.in",
            password_hash=hash_password("Super@123"),
            role=AdminRole.SUPER_ADMIN,
        )
        self.other_super = AdminUser.objects.create(
            name="OtherSuper",
            email="super2@autoriders.in",
            password_hash=hash_password("Super@123"),
            role=AdminRole.SUPER_ADMIN,
        )
        self.b1_admin = AdminUser.objects.create(
            name="B1Admin",
            email="b1admin@autoriders.in",
            password_hash=hash_password("Admin@123"),
            role=AdminRole.BRANCH_ADMIN,
            branch=self.b1,
            permissions={"can_manage_admins": True},
        )
        self.b1_target = AdminUser.objects.create(
            name="B1Target",
            email="b1target@autoriders.in",
            password_hash=hash_password("Admin@123"),
            role=AdminRole.BRANCH_OPERATOR,
            branch=self.b1,
        )
        self.b2_target = AdminUser.objects.create(
            name="B2Target",
            email="b2target@autoriders.in",
            password_hash=hash_password("Admin@123"),
            role=AdminRole.BRANCH_OPERATOR,
            branch=self.b2,
        )
        self.global_admin = AdminUser.objects.create(
            name="GlobalAdmin",
            email="global@autoriders.in",
            password_hash=hash_password("Admin@123"),
            role=AdminRole.ADMIN,
        )

    def _login(self, email: str, password: str):
        res = self.client.post("/v1/admin/auth/login", {"email": email, "password": password}, format="json")
        self.assertEqual(res.status_code, 200)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.json()['access_token']}")

    def test_only_super_admin_may_act_on_super_admin(self):
        self._login("b1admin@autoriders.in", "Admin@123")
        for action in ("activate", "deactivate", "reset-password"):
            res = self.client.post(f"/v1/admin/admins/{self.super_admin.id}/{action}")
            self.assertEqual(res.status_code, 403)

        self._login("super@autoriders.in", "Super@123")
        res = self.client.post(f"/v1/admin/admins/{self.other_super.id}/reset-password")
        self.assertEqual(res.status_code, 200)

    def test_cannot_act_on_own_account(self):
        self._login("b1admin@autoriders.in", "Admin@123")
        for action in ("activate", "deactivate", "reset-password"):
            res = self.client.post(f"/v1/admin/admins/{self.b1_admin.id}/{action}")
            self.assertEqual(res.status_code, 400)

        self._login("super@autoriders.in", "Super@123")
        res = self.client.post(f"/v1/admin/admins/{self.super_admin.id}/reset-password")
        self.assertEqual(res.status_code, 400)

    def test_branch_scope_enforced_for_non_super_admin(self):
        self._login("b1admin@autoriders.in", "Admin@123")
        self.assertEqual(self.client.post(f"/v1/admin/admins/{self.b2_target.id}/deactivate").status_code, 403)
        self.assertEqual(self.client.post(f"/v1/admin/admins/{self.global_admin.id}/deactivate").status_code, 403)

        res = self.client.post(f"/v1/admin/admins/{self.b1_target.id}/deactivate")
        self.assertEqual(res.status_code, 200)
        self.b1_target.refresh_from_db()
        self.assertFalse(self.b1_target.is_active)

    def test_reset_password_audit_log_excludes_password(self):
        self._login("b1admin@autoriders.in", "Admin@123")
        res = self.client.post(f"/v1/admin/admins/{self.b1_target.id}/reset-password")
        self.assertEqual(res.status_code, 200)
        temp_pw = res.json()["temp_password"]

        log = AuditLog.objects.filter(
            admin=self.b1_admin,
            action="RESET_ADMIN_PASSWORD",
            target_type="admin_user",
            target_id=self.b1_target.id,
        ).first()
        self.assertIsNotNone(log)
        self.assertEqual(log.details.get("target_email"), self.b1_target.email)
        self.assertNotIn(temp_pw, str(log.details))
