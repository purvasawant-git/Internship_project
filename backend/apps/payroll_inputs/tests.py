from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth.models import Group
from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import AdminBranchScope, AdminProfile, Branch, User, UserType
from apps.categories.models import RideCategory
from apps.drivers.models import Driver
from apps.payroll_inputs.models import DriverSalaryPackage


class OvertimeRateEndpointTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.b1 = Branch.objects.create(name="OT_BRANCH_1", state="Maharashtra")
        self.b2 = Branch.objects.create(name="OT_BRANCH_2", state="Gujarat")
        self.cat1 = RideCategory.objects.create(name="OT_CAT_1", type="Corporate", branch=self.b1)
        self.cat2 = RideCategory.objects.create(name="OT_CAT_2", type="Corporate", branch=self.b2)

        self.pm = User.objects.create_user(
            username="ot_pm@autoriders.in",
            email="ot_pm@autoriders.in",
            password="Password@123",
            user_type=UserType.ADMIN,
        )
        self.pm.groups.add(Group.objects.get(name="payroll_manager"))
        pm_prof = AdminProfile.objects.create(user=self.pm, name="OT PM", branch=self.b1)
        AdminBranchScope.objects.create(admin_profile=pm_prof, branch=self.b1)

        self.viewer = User.objects.create_user(
            username="ot_viewer@autoriders.in",
            email="ot_viewer@autoriders.in",
            password="Password@123",
            user_type=UserType.ADMIN,
        )
        self.viewer.groups.add(Group.objects.get(name="viewer"))
        v_prof = AdminProfile.objects.create(user=self.viewer, name="OT Viewer", branch=self.b1)
        AdminBranchScope.objects.create(admin_profile=v_prof, branch=self.b1)

        u1 = User.objects.create_user(username="9222222201", mobile="9222222201", password="Password@123", user_type=UserType.DRIVER)
        self.d_ok = Driver.objects.create(user=u1, name="OT DRIVER OK", mobile="9222222201", branch=self.b1, ride_category=self.cat1)
        DriverSalaryPackage.objects.create(
            driver=self.d_ok,
            basic=Decimal("15000.00"),
            hra=Decimal("3000.00"),
            convenience=Decimal("2000.00"),
            other_allowance=Decimal("5000.00"),
            overtime_rate=Decimal("125.00"),
        )

        u2 = User.objects.create_user(username="9222222202", mobile="9222222202", password="Password@123", user_type=UserType.DRIVER)
        self.d_no_pkg = Driver.objects.create(user=u2, name="OT DRIVER NO PKG", mobile="9222222202", branch=self.b1, ride_category=self.cat1)

        u3 = User.objects.create_user(username="9222222203", mobile="9222222203", password="Password@123", user_type=UserType.DRIVER)
        self.d_zero = Driver.objects.create(user=u3, name="OT DRIVER ZERO", mobile="9222222203", branch=self.b1, ride_category=self.cat1)
        DriverSalaryPackage.objects.create(driver=self.d_zero, basic=Decimal("0.00"))

        u4 = User.objects.create_user(username="9222222204", mobile="9222222204", password="Password@123", user_type=UserType.DRIVER)
        self.d_inactive = Driver.objects.create(user=u4, name="OT DRIVER INACTIVE", mobile="9222222204", branch=self.b1, ride_category=self.cat1, is_active=False)

        u5 = User.objects.create_user(username="9222222205", mobile="9222222205", password="Password@123", user_type=UserType.DRIVER)
        self.d_other_branch = Driver.objects.create(user=u5, name="OT DRIVER B2", mobile="9222222205", branch=self.b2, ride_category=self.cat2)
        DriverSalaryPackage.objects.create(driver=self.d_other_branch, basic=Decimal("14000.00"))

    def _auth(self, email: str):
        res = self.client.post("/v1/admin/auth/login", {"email": email, "password": "Password@123"}, format="json")
        self.assertEqual(res.status_code, 200)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.json()['access_token']}")

    def test_list_and_scope_and_salary_missing_flag(self):
        self._auth("ot_viewer@autoriders.in")
        self.assertEqual(self.client.get("/v1/admin/payroll/overtime-rates").status_code, 200)
        self.assertEqual(
            self.client.put(f"/v1/admin/payroll/overtime-rates/{self.d_ok.id}", {"overtime_rate": 150}, format="json").status_code,
            403,
        )

        self._auth("ot_pm@autoriders.in")
        res = self.client.get("/v1/admin/payroll/overtime-rates")
        self.assertEqual(res.status_code, 200)
        by_id = {row["driver_id"]: row for row in res.data["items"]}
        self.assertIn(self.d_ok.id, by_id)
        self.assertIn(self.d_no_pkg.id, by_id)
        self.assertIn(self.d_zero.id, by_id)
        self.assertNotIn(self.d_inactive.id, by_id)
        self.assertNotIn(self.d_other_branch.id, by_id)

        self.assertFalse(by_id[self.d_ok.id]["salary_missing"])
        self.assertEqual(by_id[self.d_ok.id]["overtime_rate"], 125.0)
        self.assertTrue(by_id[self.d_no_pkg.id]["salary_missing"])
        self.assertIsNone(by_id[self.d_no_pkg.id]["overtime_rate"])
        self.assertTrue(by_id[self.d_zero.id]["salary_missing"])
        self.assertIsNone(by_id[self.d_zero.id]["overtime_rate"])

    def test_update_validation_preservation_and_mongo_log(self):
        self._auth("ot_pm@autoriders.in")

        # Cannot set rate for missing or zero-basic package
        self.assertEqual(
            self.client.put(f"/v1/admin/payroll/overtime-rates/{self.d_no_pkg.id}", {"overtime_rate": 100}, format="json").status_code,
            400,
        )
        self.assertEqual(
            self.client.put(f"/v1/admin/payroll/overtime-rates/{self.d_zero.id}", {"overtime_rate": 100}, format="json").status_code,
            400,
        )

        # Out-of-scope branch rejected
        self.assertEqual(
            self.client.put(f"/v1/admin/payroll/overtime-rates/{self.d_other_branch.id}", {"overtime_rate": 100}, format="json").status_code,
            404,
        )

        # Invalid values rejected
        for bad_val in (-1, "abc", None, True, 1000000):
            r = self.client.put(f"/v1/admin/payroll/overtime-rates/{self.d_ok.id}", {"overtime_rate": bad_val}, format="json")
            self.assertEqual(r.status_code, 400, f"Expected 400 for {bad_val!r}")

        # Valid update preserves salary fields & logs Mongo failure without failing save
        with patch("apps.payroll_inputs.views.is_mongo_available", return_value=True), patch(
            "apps.payroll_inputs.views.upsert_versioned_rule", side_effect=RuntimeError("Mongo down")
        ), self.assertLogs("apps.payroll_inputs.views", level="WARNING") as cm:
            ok = self.client.patch(
                f"/v1/admin/payroll/overtime-rates/{self.d_ok.id}",
                {"overtime_rate": "185.50", "basic": 99999},
                format="json",
            )
            self.assertEqual(ok.status_code, 200)
            self.assertEqual(ok.data["overtime_rate"], 185.5)
            self.assertTrue(any("Failed to sync DriverSalaryPackage" in msg for msg in cm.output))

        pkg = self.d_ok.salary_packages.filter(effective_to__isnull=True).first()
        self.assertEqual(pkg.overtime_rate, Decimal("185.50"))
        self.assertEqual(pkg.basic, Decimal("15000.00"))
        self.assertEqual(pkg.hra, Decimal("3000.00"))
        self.assertEqual(pkg.convenience, Decimal("2000.00"))
        self.assertEqual(pkg.other_allowance, Decimal("5000.00"))

        # Saving salary without overtime_rate must NOT reset overtime_rate
        sal_res = self.client.put(
            f"/v1/admin/payroll/salaries/{self.d_ok.id}",
            {"basic": 16000},
            format="json",
        )
        self.assertEqual(sal_res.status_code, 200)
        pkg.refresh_from_db()
        self.assertEqual(pkg.basic, Decimal("16000.00"))
        self.assertEqual(pkg.overtime_rate, Decimal("185.50"))

    def test_effective_dating_versioning_no_overlap_and_tax_rules(self):
        from datetime import date
        from django.db import IntegrityError, transaction
        from apps.payroll_inputs.models import TaxRegimeRule

        self._auth("ot_pm@autoriders.in")

        # DB exclusion constraint blocks overlapping DriverSalaryPackage ranges
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                DriverSalaryPackage.objects.create(
                    driver=self.d_ok,
                    effective_from=date(2026, 6, 1),
                    basic=Decimal("18000.00"),
                )

        # Edit salary effective 2027-02 -> closes previous version at 2027-02-01 and preserves overtime_rate
        r_feb = self.client.put(
            f"/v1/admin/payroll/salaries/{self.d_ok.id}",
            {"basic": 20000, "effective_from": "2027-02"},
            format="json",
        )
        self.assertEqual(r_feb.status_code, 200)
        self.assertEqual(r_feb.data["effective_from"], "2027-02-01")
        self.assertEqual(r_feb.data["overtime_rate"], 125.0)

        # Jan 2027 still sees old basic=15000; Feb 2027 sees 20000
        g_jan = self.client.get("/v1/admin/payroll/salaries?effective_from=2027-01")
        jan_row = next(x for x in g_jan.data["items"] if x["driver_id"] == self.d_ok.id)
        self.assertEqual(jan_row["basic"], 15000.0)
        self.assertEqual(jan_row["effective_to"], "2027-02-01")

        g_feb = self.client.get("/v1/admin/payroll/salaries?effective_from=2027-02")
        feb_row = next(x for x in g_feb.data["items"] if x["driver_id"] == self.d_ok.id)
        self.assertEqual(feb_row["basic"], 20000.0)
        self.assertIsNone(feb_row["effective_to"])

        # TaxRegimeRule effective dating
        tr = TaxRegimeRule.objects.create(branch=self.b1, branch_state="OT_BRANCH_1", pf_rate=Decimal("12.00"))
        r_tr = self.client.patch(
            f"/v1/admin/payroll/tax-rules/{tr.id}",
            {"pf": {"rate": 13.0, "base": "Gross"}, "effective_from": "2027-02", "version": tr.version},
            format="json",
        )
        self.assertEqual(r_tr.status_code, 200)
        self.assertEqual(r_tr.data["effective_from"], "2027-02-01")
        tr.refresh_from_db()
        self.assertEqual(tr.effective_to, date(2027, 2, 1))

    def test_pp5_holds_arrears_reimbursements_and_settlements_crud_and_scope(self):
        self._auth("ot_pm@autoriders.in")

        # 1. Holds (Stop Salary)
        h_post = self.client.post(
            "/v1/admin/payroll/holds",
            {"driver_id": self.d_ok.id, "effective_pay_month": 202612, "reason": "Pending clearance"},
            format="json",
        )
        self.assertEqual(h_post.status_code, 201)
        hid = h_post.data["id"]
        self.assertEqual(self.client.get("/v1/admin/payroll/holds").status_code, 200)
        h_patch = self.client.patch(f"/v1/admin/payroll/holds/{hid}", {"status": "RESUMED"}, format="json")
        self.assertEqual(h_patch.data["status"], "RESUMED")

        # 2. Arrears
        a_post = self.client.post(
            "/v1/admin/payroll/arrears",
            {"driver_id": self.d_ok.id, "arrear_for_month": 202611, "payout_pay_month": 202612, "basic_diff": 1200, "hra_diff": 300},
            format="json",
        )
        self.assertEqual(a_post.status_code, 201)
        self.assertEqual(a_post.data["grand_total"], 1500.0)
        self.assertEqual(self.client.get("/v1/admin/payroll/arrears").status_code, 200)

        # 3. Reimbursements
        r_post = self.client.post(
            "/v1/admin/payroll/reimbursements",
            {"driver_id": self.d_ok.id, "expense_type": "TOLL", "bill_date": "2026-12-10", "claimed_amount": 450, "payout_pay_month": 202612},
            format="json",
        )
        self.assertEqual(r_post.status_code, 201)
        self.assertEqual(r_post.data["approved_amount"], 450.0)
        self.assertEqual(self.client.get("/v1/admin/payroll/reimbursements").status_code, 200)

        # 4. Settlements
        s_post = self.client.post(
            "/v1/admin/payroll/settlements",
            {"driver_id": self.d_ok.id, "leaving_date": "2026-12-20", "earned_salary": 15000, "gratuity": 5000, "deductions": 1000, "is_locked": True},
            format="json",
        )
        self.assertEqual(s_post.status_code, 201)
        self.assertEqual(s_post.data["net_pay"], 19000.0)
        sid = s_post.data["id"]
        # Locked settlement cannot be edited
        self.assertEqual(self.client.patch(f"/v1/admin/payroll/settlements/{sid}", {"gratuity": 6000}, format="json").status_code, 409)

        # Out-of-scope driver refused (404)
        self.assertEqual(
            self.client.post("/v1/admin/payroll/holds", {"driver_id": self.d_other_branch.id, "effective_pay_month": 202612}, format="json").status_code,
            404,
        )

    def test_add_driver_creates_profile_and_salary_package_realtime(self):
        from apps.accounts.models import AdminProfile, User, UserType
        from django.contrib.auth.models import Group
        from apps.drivers.models import Driver

        sa = User.objects.create_user(username="drv_sa@autoriders.in", email="drv_sa@autoriders.in", password="Password@123", user_type=UserType.ADMIN)
        sa.groups.add(Group.objects.get(name="super_admin"))
        AdminProfile.objects.create(user=sa)
        self._auth("drv_sa@autoriders.in")

        res = self.client.post(
            "/v1/admin/drivers",
            {
                "name": "NEW CHAUFFEUR",
                "mobile": "9888888801",
                "doj": "2026-06-15",
                "gender": "Male",
                "is_active": True,
                "branch_id": self.b1.id,
                "ride_category_id": self.cat1.id,
                "is_disabled": True,
                "disability_details": "Hearing aid",
                "blood_group": "O+",
                "address": "Andheri West, Mumbai",
                "basic": 14000,
                "hra": 2000,
                "convenience": 1500,
                "other_allowance": 500,
                "overtime_rate": 150,
            },
            format="json",
        )
        self.assertEqual(res.status_code, 201)
        drv_id = res.data["driver"]["id"]
        drv = Driver.objects.select_related("sensitive_profile").get(id=drv_id)
        self.assertEqual(drv.sensitive_profile.blood_group, "O+")
        self.assertEqual(drv.sensitive_profile.disability_details, "Hearing aid")
        self.assertEqual(drv.sensitive_profile.address, "Andheri West, Mumbai")

        # Immediately visible in Salary, Overtime Rate (with DOJ), and Leave Tracker
        sal_res = self.client.get(f"/v1/admin/payroll/salaries?branch_id={self.b1.id}")
        sal_row = next(x for x in sal_res.data["items"] if x["driver_id"] == drv_id)
        self.assertEqual(sal_row["basic"], 14000.0)
        self.assertEqual(sal_row["total_package"], 18000.0)

        ot_res = self.client.get(f"/v1/admin/payroll/overtime-rates?branch_id={self.b1.id}")
        ot_row = next(x for x in ot_res.data["items"] if x["driver_id"] == drv_id)
        self.assertEqual(ot_row["doj"], "2026-06-15")
        self.assertEqual(ot_row["overtime_rate"], 150.0)

        lv_res = self.client.get(f"/v1/admin/leaves/employee?year=2026&branch_id={self.b1.id}")
        lv_row = next(x for x in lv_res.data["items"] if x["driver_id"] == drv_id)
        self.assertEqual(lv_row["joining_date"], "2026-06-15")
