from django.contrib.auth.models import Group
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.accounts.models import AdminBranchScope, AdminProfile, Branch, User, UserType
from apps.accounts.rbac import get_allowed_branches, has_perm, is_super_admin
from apps.audit.models import AuditLog


@override_settings(ROOT_URLCONF="apps.accounts.urls")
class Phase3AuthAndRBACTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.b1 = Branch.objects.create(name="Mumbai", state="Maharashtra")
        self.b2 = Branch.objects.create(name="Pune", state="Maharashtra")

        # Seeded super_admin from migration 0003
        self.sa = User.objects.get(username="admin@autoriders.in")

        # Create a Branch Admin scoped ONLY to b1
        self.ba = User.objects.create_user(username="ba@autoriders.in", email="ba@autoriders.in", password="Password@123", user_type=UserType.ADMIN)
        self.ba.groups.add(Group.objects.get(name="branch_admin"))
        ba_prof = AdminProfile.objects.create(user=self.ba, name="BA Mumbai", branch=self.b1)
        AdminBranchScope.objects.create(admin_profile=ba_prof, branch=self.b1)

        # Create an Operator with NO scope rows -> empty scope = no access
        self.op = User.objects.create_user(username="op@autoriders.in", email="op@autoriders.in", password="Password@123", user_type=UserType.ADMIN)
        self.op.groups.add(Group.objects.get(name="operator"))
        AdminProfile.objects.create(user=self.op, name="OP Unscoped")

        # Create a Payroll Manager scoped to b1
        self.pm = User.objects.create_user(username="pm@autoriders.in", email="pm@autoriders.in", password="Password@123", user_type=UserType.ADMIN)
        self.pm.groups.add(Group.objects.get(name="payroll_manager"))
        pm_prof = AdminProfile.objects.create(user=self.pm, name="PM Mumbai", branch=self.b1)
        AdminBranchScope.objects.create(admin_profile=pm_prof, branch=self.b1)

    def test_rbac_matrix_and_empty_scope(self):
        self.assertTrue(is_super_admin(self.sa))
        self.assertIsNone(get_allowed_branches(self.sa))

        # Scoped roles: empty scope = [], never None
        self.assertEqual(get_allowed_branches(self.op), [])
        self.assertEqual(get_allowed_branches(self.ba), [self.b1.id])
        self.assertEqual(get_allowed_branches(self.pm), [self.b1.id])

        # Permission checks
        self.assertTrue(has_perm(self.ba, "approve_leave", {"branch_id": self.b1.id}))
        self.assertFalse(has_perm(self.ba, "approve_leave", {"branch_id": self.b2.id}))
        self.assertFalse(has_perm(self.ba, "view_sensitive_profile"))
        self.assertFalse(has_perm(self.ba, "process_payroll"))
        self.assertTrue(has_perm(self.pm, "view_sensitive_profile", {"branch_id": self.b1.id}))
        self.assertTrue(has_perm(self.pm, "process_payroll", {"branch_id": self.b1.id}))
        self.assertFalse(has_perm(self.op, "approve_leave"))

    def test_all_22_permissions_matrix_coverage(self):
        import importlib
        ROLE_MATRIX = importlib.import_module("apps.accounts.migrations.0003_seed_rbac_and_super_admin").ROLE_MATRIX

        vw = User.objects.create_user(username="vw@autoriders.in", email="vw@autoriders.in", password="Password@123", user_type=UserType.ADMIN)
        vw.groups.add(Group.objects.get(name="viewer"))

        role_users = {
            "super_admin": self.sa,
            "branch_admin": self.ba,
            "operator": self.op,
            "payroll_manager": self.pm,
            "viewer": vw,
        }
        all_perms = sorted(set().union(*ROLE_MATRIX.values()))
        self.assertEqual(len(all_perms), 22)

        for role_name, usr in role_users.items():
            expected = set(ROLE_MATRIX[role_name])
            for perm in all_perms:
                self.assertEqual(
                    has_perm(usr, perm),
                    perm in expected,
                    f"Mismatch for role={role_name} perm={perm}",
                )

    def test_simplejwt_login_refresh_logout_and_deactivation(self):
        res = self.client.post("/v1/admin/auth/login", {"email": "ba@autoriders.in", "password": "Password@123"}, format="json")
        self.assertEqual(res.status_code, 200)
        access = res.json()["access_token"]
        refresh = res.json()["refresh_token"]

        # Refresh rotation
        res_ref = self.client.post("/v1/admin/auth/refresh", {"refresh": refresh}, format="json")
        self.assertEqual(res_ref.status_code, 200)
        new_refresh = res_ref.json()["refresh"]

        # Old refresh is blacklisted after rotation
        self.assertEqual(self.client.post("/v1/admin/auth/refresh", {"refresh": refresh}, format="json").status_code, 401)

        # Logout blacklists new_refresh
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
        self.assertEqual(self.client.post("/v1/admin/auth/logout", {"refresh_token": new_refresh}, format="json").status_code, 200)
        self.assertEqual(self.client.post("/v1/admin/auth/refresh", {"refresh": new_refresh}, format="json").status_code, 401)

        # Deactivation blocks access immediately even with valid access token
        self.ba.is_active = False
        self.ba.save(update_fields=["is_active"])
        self.assertEqual(self.client.get("/v1/admin/auth/me").status_code, 401)

    def test_super_admin_group_locked_and_transfer_ownership(self):
        res = self.client.post("/v1/admin/auth/login", {"email": "admin@autoriders.in", "password": "Admin@2026"}, format="json")
        self.assertEqual(res.status_code, 200)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.json()['access_token']}")
        sa_refresh = res.json()["refresh_token"]

        # Roles endpoint is read-only (405 on PUT/PATCH/DELETE)
        self.assertEqual(self.client.get("/v1/admin/roles").status_code, 200)
        self.assertEqual(self.client.put("/v1/admin/roles", {}, format="json").status_code, 405)

        # Cannot deactivate last super_admin
        self.assertEqual(self.client.post(f"/v1/admin/admins/{self.sa.id}/deactivate").status_code, 400)

        # Transfer ownership atomically promotes BA, demotes SA, blacklists SA refresh token, logs AuditLog
        res_tx = self.client.post(
            "/v1/admin/admins/transfer-ownership",
            {"target_admin_id": self.ba.id, "password": "Admin@2026"},
            format="json",
        )
        self.assertEqual(res_tx.status_code, 200)
        self.assertTrue(is_super_admin(self.ba))
        self.assertFalse(is_super_admin(self.sa))
        self.assertEqual(self.client.post("/v1/admin/auth/refresh", {"refresh": sa_refresh}, format="json").status_code, 401)
        self.assertTrue(AuditLog.objects.filter(action="ownership_transferred", target_id=self.ba.id).exists())
