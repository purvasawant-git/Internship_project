from decimal import Decimal
from django.contrib.auth.models import Group
from django.db import DatabaseError, IntegrityError, connection, transaction
from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import AdminBranchScope, AdminProfile, Branch, User, UserType
from apps.core.crypto import encrypt_sensitive_field
from apps.drivers.models import Driver, EmployeeProfile
from apps.payroll_processing.models import (
    PaymentStatus,
    PayrollLine,
    PayrollRun,
    PayrollRunStatus,
    PayrollStageLog,
)


class PayrollMakerCheckerTriggerAndExportTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.b1 = Branch.objects.create(name="Mumbai", state="Maharashtra")

        self.pm1 = User.objects.create_user(username="pm1@autoriders.in", email="pm1@autoriders.in", password="Password@123", user_type=UserType.ADMIN)
        self.pm1.groups.add(Group.objects.get(name="payroll_manager"))
        pm1_prof = AdminProfile.objects.create(user=self.pm1, name="PM One", branch=self.b1)
        AdminBranchScope.objects.create(admin_profile=pm1_prof, branch=self.b1)

        self.ba = User.objects.create_user(username="ba@autoriders.in", email="ba@autoriders.in", password="Password@123", user_type=UserType.ADMIN)
        self.ba.groups.add(Group.objects.get(name="branch_admin"))
        ba_prof = AdminProfile.objects.create(user=self.ba, name="BA One", branch=self.b1)
        AdminBranchScope.objects.create(admin_profile=ba_prof, branch=self.b1)

        drv_user = User.objects.create_user(username="9876543210", mobile="9876543210", password="Password@123", user_type=UserType.DRIVER)
        self.driver = Driver.objects.create(user=drv_user, name="Ramesh", mobile="9876543210", branch=self.b1)
        EmployeeProfile.objects.create(
            driver=self.driver,
            pan_number_enc=encrypt_sensitive_field("ABCDE1234F"),
            bank_name="HDFC",
            bank_account_no_enc=encrypt_sensitive_field("123456789012"),
            bank_ifsc="HDFC0000123",
            pf_number_enc=encrypt_sensitive_field("MH/BAN/12345"),
        )

        self.run = PayrollRun.objects.create(
            pay_month=202610,
            branch=self.b1,
            status=PayrollRunStatus.COMPUTED,
            total_drivers=1,
            total_gross=Decimal("30000.00"),
            total_deductions=Decimal("2000.00"),
            total_net_pay=Decimal("28000.00"),
            created_by=self.pm1,
        )
        self.line = PayrollLine.objects.create(
            run=self.run,
            pay_month=202610,
            driver=self.driver,
            branch=self.b1,
            days_pay=Decimal("30000.00"),
            att_gross_pay=Decimal("30000.00"),
            total_gross_payout=Decimal("30000.00"),
            total_deductions=Decimal("2000.00"),
            net_pay=Decimal("28000.00"),
        )
        self.stage_log = PayrollStageLog.objects.create(
            run=self.run,
            from_stage="NEW",
            to_stage=PayrollRunStatus.COMPUTED,
            admin=self.pm1,
            note="Initial",
        )

    def _auth_as(self, email: str):
        res = self.client.post("/v1/admin/auth/login", {"email": email, "password": "Password@123"}, format="json")
        self.assertEqual(res.status_code, 200)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.json()['access_token']}")

    def test_maker_checker_lock_publish_triggers_and_export_stripping(self):
        # 1. Maker-checker: pm1 (created_by) cannot verify their own run
        self._auth_as("pm1@autoriders.in")
        self.assertEqual(self.client.post(f"/v1/admin/payroll/runs/{self.run.id}/verify").status_code, 403)

        # 2. BA of same branch verifies, locks, and publishes
        self._auth_as("ba@autoriders.in")
        self.assertEqual(self.client.post(f"/v1/admin/payroll/runs/{self.run.id}/verify").status_code, 200)
        self.assertEqual(self.client.post(f"/v1/admin/payroll/runs/{self.run.id}/lock").status_code, 200)
        self.assertEqual(self.client.post(f"/v1/admin/payroll/runs/{self.run.id}/publish").status_code, 200)

        # 3. Export stripping: BA lacks view_sensitive_profile -> no PAN/Bank/IFSC/PF
        csv_ba = self.client.get(f"/v1/admin/payroll/runs/{self.run.id}/export").content.decode()
        self.assertNotIn("ABCDE1234F", csv_ba)
        self.assertNotIn("123456789012", csv_ba)

        # PM has view_sensitive_profile -> includes PAN/Bank/IFSC/PF
        self._auth_as("pm1@autoriders.in")
        csv_pm = self.client.get(f"/v1/admin/payroll/runs/{self.run.id}/export").content.decode()
        self.assertIn("ABCDE1234F", csv_pm)
        self.assertIn("123456789012", csv_pm)

        # 3b. XLSX Driver Salary Sheet export + sensitive field stripping
        import io
        from openpyxl import load_workbook

        self._auth_as("ba@autoriders.in")
        xlsx_ba_res = self.client.get(f"/v1/admin/payroll/runs/{self.run.id}/export?export_format=xlsx")
        self.assertEqual(xlsx_ba_res.status_code, 200)
        wb_ba = load_workbook(io.BytesIO(xlsx_ba_res.content))
        ws_ba = wb_ba.active
        self.assertEqual(ws_ba["H1"].value, "DRIVER SALARY SHEET")
        self.assertEqual(ws_ba["A3"].value, "Employee Details")
        self.assertEqual(ws_ba["H3"].value, "SALARY PACKAGE")
        self.assertEqual(ws_ba["AQ3"].value, "TOTAL GROSS PAYOUT")
        self.assertEqual(ws_ba["BC3"].value, "NET PAY PAID TO EMPLOYEE")
        self.assertIn(ws_ba["D5"].value, (None, ""))

        self._auth_as("pm1@autoriders.in")
        xlsx_pm_res = self.client.get(f"/v1/admin/payroll/runs/{self.run.id}/export?export_format=xlsx")
        self.assertEqual(xlsx_pm_res.status_code, 200)
        wb_pm = load_workbook(io.BytesIO(xlsx_pm_res.content))
        self.assertEqual(wb_pm.active["D5"].value, "ABCDE1234F")

        # 4. Allowed post-publish update: payment_status & utr_reference
        res_pay = self.client.patch(
            f"/v1/admin/payroll/lines/{self.line.id}/payment",
            {"payment_status": PaymentStatus.PAID, "utr_reference": "UTR999"},
            format="json",
        )
        self.assertEqual(res_pay.status_code, 200)

        # 5. PostgreSQL PL/pgSQL triggers block amount mutations, deletes, and stage_log tampering
        if connection.vendor == "postgresql":
            with self.assertRaises(DatabaseError):
                with transaction.atomic():
                    PayrollLine.objects.filter(id=self.line.id).update(net_pay=Decimal("99999.00"))
            with self.assertRaises(DatabaseError):
                with transaction.atomic():
                    PayrollRun.objects.filter(id=self.run.id).update(total_net_pay=Decimal("99999.00"))
            with self.assertRaises(DatabaseError):
                with transaction.atomic():
                    self.stage_log.delete()


class PayrollSalarySingleSourceOfTruthTests(TestCase):
    def setUp(self):
        from apps.categories.models import RideCategory
        from apps.chauffeur_management.attendance.models import AttendanceMaster
        from apps.payroll_inputs.models import (
            DriverLoan,
            DriverSalaryPackage,
            LoanStatus,
            TaxRegimeRule,
        )
        from apps.payroll_inputs.services import generate_loan_schedule
        from datetime import date

        self.client = APIClient()
        self.b1 = Branch.objects.create(name="SAL_TEST_BRANCH", state="Maharashtra")
        TaxRegimeRule.objects.create(
            branch=self.b1,
            branch_state="SAL_TEST_BRANCH (Maharashtra)",
            pf_rate=Decimal("12.00"),
            esic_rate=Decimal("0.75"),
            esic_wage_ceiling=Decimal("21000.00"),
            effective_from=date(2025, 1, 1),
        )
        self.cat1 = RideCategory.objects.create(name="SAL_CAT", type="Corporate", branch=self.b1, duty_hours=Decimal("9.0"))

        self.pm = User.objects.create_user(
            username="sal_pm@autoriders.in",
            email="sal_pm@autoriders.in",
            password="Password@123",
            user_type=UserType.ADMIN,
        )
        self.pm.groups.add(Group.objects.get(name="payroll_manager"))
        pm_prof = AdminProfile.objects.create(user=self.pm, name="SAL PM", branch=self.b1)
        AdminBranchScope.objects.create(admin_profile=pm_prof, branch=self.b1)

        u1 = User.objects.create_user(username="9111111101", mobile="9111111101", password="Password@123", user_type=UserType.DRIVER)
        self.d_ok = Driver.objects.create(user=u1, name="DRIVER WITH PKG", mobile="9111111101", branch=self.b1, ride_category=self.cat1)
        DriverSalaryPackage.objects.create(
            driver=self.d_ok,
            basic=Decimal("15000.00"),
            hra=Decimal("3000.00"),
            convenience=Decimal("2000.00"),
            other_allowance=Decimal("5000.00"),
            overtime_rate=Decimal("150.00"),
        )

        u2 = User.objects.create_user(username="9111111102", mobile="9111111102", password="Password@123", user_type=UserType.DRIVER)
        self.d_missing = Driver.objects.create(user=u2, name="DRIVER NO PKG", mobile="9111111102", branch=self.b1, ride_category=self.cat1)

        u3 = User.objects.create_user(username="9111111103", mobile="9111111103", password="Password@123", user_type=UserType.DRIVER)
        self.d_zero = Driver.objects.create(user=u3, name="DRIVER ZERO BASIC", mobile="9111111103", branch=self.b1, ride_category=self.cat1)
        DriverSalaryPackage.objects.create(driver=self.d_zero, basic=Decimal("0.00"))

        # Attendance in Dec 2026
        for drv in (self.d_ok, self.d_missing, self.d_zero):
            AttendanceMaster.objects.create(
                driver=drv,
                branch=self.b1,
                date=date(2026, 12, 1),
                status="overtime" if drv == self.d_ok else "present",
                overtime_hours=Decimal("2.00") if drv == self.d_ok else Decimal("0.00"),
            )

        # Loan on d_missing must NOT be deducted when salary_missing=True
        self.loan_missing = DriverLoan.objects.create(
            loan_code="LN-MISS-1",
            driver=self.d_missing,
            principal=Decimal("5000.00"),
            interest_rate=Decimal("0.00"),
            installments=5,
            monthly_emi=Decimal("1000.00"),
            balance_amount=Decimal("5000.00"),
            status=LoanStatus.ACTIVE,
            disbursed_at=date(2026, 11, 1),
        )
        generate_loan_schedule(self.loan_missing)

    def test_salary_api_ot_rate_and_logged_mongo_failure(self):
        from datetime import date
        from unittest.mock import patch

        res = self.client.post("/v1/admin/auth/login", {"email": "sal_pm@autoriders.in", "password": "Password@123"}, format="json")
        self.assertEqual(res.status_code, 200)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.json()['access_token']}")

        # Negative overtime_rate rejected
        bad = self.client.put(f"/v1/admin/payroll/salaries/{self.d_ok.id}", {"overtime_rate": -10}, format="json")
        self.assertEqual(bad.status_code, 400)

        # Valid save + Mongo sync failure is logged and does NOT fail the save
        with patch("apps.payroll_inputs.views.is_mongo_available", return_value=True), patch(
            "apps.payroll_inputs.views.upsert_versioned_rule", side_effect=RuntimeError("Mongo down")
        ) as mock_upsert, self.assertLogs("apps.payroll_inputs.views", level="WARNING") as cm:
            ok = self.client.put(
                f"/v1/admin/payroll/salaries/{self.d_ok.id}",
                {"convenience": 2200, "overtime_rate": 175},
                format="json",
            )
            self.assertEqual(ok.status_code, 200)
            self.assertEqual(ok.data["overtime_rate"], 175.0)
            self.assertEqual(ok.data["convenience"], 2200.0)
            payload_sent = mock_upsert.call_args[0][3]
            self.assertEqual(payload_sent["components"]["earnings"]["conveyance"], 2200.0)
            self.assertEqual(payload_sent["components"]["overtime"]["ot_rate_per_hour"], 175.0)
            self.assertTrue(any("Failed to sync DriverSalaryPackage" in msg for msg in cm.output))

    def test_run_monthly_payroll_pg_only_and_salary_missing_rows(self):
        from apps.payroll_inputs.models import InstallmentStatus
        from apps.payroll_processing.services import run_monthly_payroll

        run = run_monthly_payroll(202612, self.b1.id, None, self.pm)
        lines_by_drv = {li.driver_id: li for li in run.lines.all()}

        # d_ok computed from PostgreSQL including overtime_rate + breakdown matches totals
        li_ok = lines_by_drv[self.d_ok.id]
        self.assertFalse(li_ok.salary_missing)
        self.assertEqual(li_ok.total_ot, Decimal("300.00"))  # 2h * 150
        self.assertGreater(li_ok.total_gross_payout, Decimal("0.00"))
        bd = li_ok.package_snapshot["breakdown"]
        att_sum = sum(Decimal(str(v)) for v in bd["att_salary"].values())
        self.assertEqual(att_sum, li_ok.days_pay)
        allw_sum = Decimal(str(bd["allowances"]["reimbursement"])) + Decimal(str(bd["allowances"]["arrears"]))
        self.assertEqual(allw_sum, li_ok.extra_allowances_total)
        self.assertEqual(Decimal(str(bd["ot"]["current_ot"])), li_ok.total_ot)
        ded_sum = sum(
            Decimal(str(bd["deductions"][k]))
            for k in ("pf_emp", "esic_emp", "pt", "loan")
        )
        self.assertEqual(ded_sum, li_ok.total_deductions)
        self.assertEqual(li_ok.attendance_snapshot["days_in_month"], 31)
        self.assertEqual(li_ok.attendance_snapshot["present_days"], 1)

        # d_missing & d_zero get salary_missing=True, null money fields, attendance preserved
        for drv in (self.d_missing, self.d_zero):
            li = lines_by_drv[drv.id]
            self.assertTrue(li.salary_missing)
            self.assertEqual(li.package_snapshot, {})
            self.assertIsNone(li.days_pay)
            self.assertIsNone(li.att_gross_pay)
            self.assertIsNone(li.total_ot)
            self.assertIsNone(li.total_gross_payout)
            self.assertIsNone(li.total_deductions)
            self.assertIsNone(li.net_pay)
            self.assertEqual(li.attendance_snapshot["paid_days"], 31.0)
            self.assertEqual(li.attendance_snapshot["days_in_month"], 31)

        # Totals exclude salary_missing rows
        self.assertEqual(run.total_gross, li_ok.total_gross_payout)
        self.assertEqual(run.total_net_pay, li_ok.net_pay)

        # Loan on d_missing was NOT deducted
        self.loan_missing.refresh_from_db()
        self.assertEqual(self.loan_missing.repaid_amount, Decimal("0.00"))
        self.assertFalse(self.loan_missing.schedule.filter(status=InstallmentStatus.DEDUCTED).exists())

    def test_import_mongo_salary_configs_dry_run_mismatches_and_category_report(self):
        from io import StringIO
        from datetime import date
        from unittest.mock import patch
        from django.core.management import call_command

        fake_driver_docs = [
            {
                "scope": "driver",
                "scope_id": self.d_ok.id,
                "is_active": True,
                "effective_from": "2026-10-01",
                "components": {
                    "earnings": {"basic": 99999, "hra": 3000, "conveyance": 2000, "other_allowance": 5000},
                    "overtime": {"ot_rate_per_hour": 150},
                },
            },
            {
                "scope": "driver",
                "scope_id": self.d_zero.id,
                "is_active": True,
                "effective_from": "2026-10-01",
                "components": {
                    "earnings": {"basic": 14000, "hra": 2500, "conveyance": 1600, "other_allowance": 4000},
                    "overtime": {"ot_rate_per_hour": 120},
                },
            },
        ]
        fake_cat_docs = [
            {
                "scope": "category",
                "scope_id": self.cat1.id,
                "is_active": True,
                "effective_from": "2026-10-01",
                "components": {
                    "earnings": {"basic": 12000, "hra": 2400, "conveyance": 1500, "other_allowance": 3500},
                    "overtime": {"ot_rate_per_hour": 110},
                },
            }
        ]

        class FakeCursor(list):
            def sort(self, *args, **kwargs):
                return self

        class FakeCol:
            def find(self, query, *args, **kwargs):
                if query.get("scope") == "driver":
                    return FakeCursor(fake_driver_docs)
                return FakeCursor(fake_cat_docs)

        out = StringIO()
        with patch("apps.payroll_inputs.management.commands.import_mongo_salary_configs.is_mongo_available", return_value=True), patch(
            "apps.payroll_inputs.management.commands.import_mongo_salary_configs.get_mongo_db", return_value={"salary_configs": FakeCol()}
        ):
            call_command("import_mongo_salary_configs", "--dry-run", stdout=out)

        text = out.getvalue()
        self.assertIn("DRY-RUN", text)
        self.assertIn(f"MISMATCH Driver {self.d_ok.id}", text)
        self.assertIn(f"CATEGORY-ONLY Driver {self.d_missing.id}", text)

        # Dry-run did NOT overwrite d_ok or fill d_zero
        pkg_ok = self.d_ok.salary_packages.get(effective_to__isnull=True)
        pkg_zero = self.d_zero.salary_packages.get(effective_to__isnull=True)
        self.assertEqual(pkg_ok.basic, Decimal("15000.00"))
        self.assertEqual(pkg_zero.basic, Decimal("0.00"))

        # Live run fills d_zero (0 -> 14000) without overwriting d_ok (15000 != 99999)
        out2 = StringIO()
        with patch("apps.payroll_inputs.management.commands.import_mongo_salary_configs.is_mongo_available", return_value=True), patch(
            "apps.payroll_inputs.management.commands.import_mongo_salary_configs.get_mongo_db", return_value={"salary_configs": FakeCol()}
        ):
            call_command("import_mongo_salary_configs", stdout=out2)

        pkg_ok.refresh_from_db()
        pkg_zero.refresh_from_db()
        self.assertEqual(pkg_ok.basic, Decimal("15000.00"))
        self.assertEqual(pkg_zero.basic, Decimal("14000.00"))
        self.assertEqual(pkg_zero.convenience, Decimal("1600.00"))
        self.assertEqual(pkg_zero.overtime_rate, Decimal("120.00"))

    def test_payroll_process_api_rerun_and_lock_with_missing_salary(self):
        from apps.payroll_inputs.models import DriverSalaryPackage

        # Add a branch admin for verify/lock (maker-checker)
        ba = User.objects.create_user(
            username="sal_ba@autoriders.in",
            email="sal_ba@autoriders.in",
            password="Password@123",
            user_type=UserType.ADMIN,
        )
        ba.groups.add(Group.objects.get(name="branch_admin"))
        ba_prof = AdminProfile.objects.create(user=ba, name="SAL BA", branch=self.b1)
        AdminBranchScope.objects.create(admin_profile=ba_prof, branch=self.b1)

        # Login as PM and run payroll via API
        res_login = self.client.post("/v1/admin/auth/login", {"email": "sal_pm@autoriders.in", "password": "Password@123"}, format="json")
        self.assertEqual(res_login.status_code, 200)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {res_login.json()['access_token']}")

        r_post = self.client.post("/v1/admin/payroll/runs", {"pay_month": 202612, "branch_id": self.b1.id}, format="json")
        self.assertEqual(r_post.status_code, 201)
        run_id = r_post.data["id"]

        r_det = self.client.get(f"/v1/admin/payroll/runs/{run_id}")
        self.assertEqual(r_det.status_code, 200)
        by_drv = {li["driver_id"]: li for li in r_det.data["lines"]}
        self.assertTrue(by_drv[self.d_missing.id]["salary_missing"])
        self.assertIsNone(by_drv[self.d_missing.id]["net_pay"])
        self.assertEqual(by_drv[self.d_missing.id]["attendance_snapshot"]["paid_days"], 31.0)

        # Accounts saves package for d_missing -> re-run fills in the row
        DriverSalaryPackage.objects.create(
            driver=self.d_missing,
            basic=Decimal("12000.00"),
            hra=Decimal("2000.00"),
            convenience=Decimal("1000.00"),
            other_allowance=Decimal("3000.00"),
        )
        r_rerun = self.client.post("/v1/admin/payroll/runs", {"pay_month": 202612, "branch_id": self.b1.id}, format="json")
        self.assertEqual(r_rerun.status_code, 201)
        r_det2 = self.client.get(f"/v1/admin/payroll/runs/{run_id}")
        by_drv2 = {li["driver_id"]: li for li in r_det2.data["lines"]}
        self.assertFalse(by_drv2[self.d_missing.id]["salary_missing"])
        self.assertIsNotNone(by_drv2[self.d_missing.id]["net_pay"])
        # d_zero is still missing
        self.assertTrue(by_drv2[self.d_zero.id]["salary_missing"])

        # BA verifies and locks even with d_zero still salary_missing=True
        res_ba = self.client.post("/v1/admin/auth/login", {"email": "sal_ba@autoriders.in", "password": "Password@123"}, format="json")
        self.assertEqual(res_ba.status_code, 200)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {res_ba.json()['access_token']}")
        from datetime import date
        from unittest.mock import patch
        with patch("apps.chauffeur_management.attendance.rulebook.ist_today", return_value=date(2027, 1, 2)):
            self.assertEqual(self.client.post(f"/v1/admin/payroll/runs/{run_id}/verify").status_code, 200)
        r_lock = self.client.post(f"/v1/admin/payroll/runs/{run_id}/lock")
        self.assertEqual(r_lock.status_code, 200)
        self.assertEqual(r_lock.data["status"], "LOCKED")

    def test_pp4_block_verified_rerun_and_reopen_flow(self):
        ba = User.objects.create_user(
            username="pp4_ba@autoriders.in",
            email="pp4_ba@autoriders.in",
            password="Password@123",
            user_type=UserType.ADMIN,
        )
        ba.groups.add(Group.objects.get(name="branch_admin"))
        ba_prof = AdminProfile.objects.create(user=ba, name="PP4 BA", branch=self.b1)
        AdminBranchScope.objects.create(admin_profile=ba_prof, branch=self.b1)

        viewer = User.objects.create_user(
            username="pp4_viewer@autoriders.in",
            email="pp4_viewer@autoriders.in",
            password="Password@123",
            user_type=UserType.ADMIN,
        )
        viewer.groups.add(Group.objects.get(name="viewer"))
        v_prof = AdminProfile.objects.create(user=viewer, name="PP4 Viewer", branch=self.b1)
        AdminBranchScope.objects.create(admin_profile=v_prof, branch=self.b1)

        # PM creates run -> COMPUTED
        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {self.client.post('/v1/admin/auth/login', {'email': 'sal_pm@autoriders.in', 'password': 'Password@123'}, format='json').json()['access_token']}"
        )
        r_post = self.client.post("/v1/admin/payroll/runs", {"pay_month": 202612, "branch_id": self.b1.id}, format="json")
        self.assertEqual(r_post.status_code, 201)
        run_id = r_post.data["id"]

        # BA verify before month end is blocked (409), allowed once month has ended
        ba_tok = self.client.post("/v1/admin/auth/login", {"email": "pp4_ba@autoriders.in", "password": "Password@123"}, format="json").json()["access_token"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {ba_tok}")
        from datetime import date
        from unittest.mock import patch
        with patch("apps.chauffeur_management.attendance.rulebook.ist_today", return_value=date(2026, 12, 29)):
            self.assertEqual(self.client.post(f"/v1/admin/payroll/runs/{run_id}/verify").status_code, 409)
        with patch("apps.chauffeur_management.attendance.rulebook.ist_today", return_value=date(2027, 1, 2)):
            self.assertEqual(self.client.post(f"/v1/admin/payroll/runs/{run_id}/verify").status_code, 200)

        # Re-running VERIFIED run is blocked (409)
        pm_tok = self.client.post("/v1/admin/auth/login", {"email": "sal_pm@autoriders.in", "password": "Password@123"}, format="json").json()["access_token"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {pm_tok}")
        r_blocked = self.client.post("/v1/admin/payroll/runs", {"pay_month": 202612, "branch_id": self.b1.id}, format="json")
        self.assertEqual(r_blocked.status_code, 409)

        # Viewer cannot reopen (403)
        v_tok = self.client.post("/v1/admin/auth/login", {"email": "pp4_viewer@autoriders.in", "password": "Password@123"}, format="json").json()["access_token"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {v_tok}")
        self.assertEqual(self.client.post(f"/v1/admin/payroll/runs/{run_id}/reopen", {"reason": "fix"}, format="json").status_code, 403)

        # Blank reason rejected (400)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {pm_tok}")
        self.assertEqual(self.client.post(f"/v1/admin/payroll/runs/{run_id}/reopen", {"reason": "   "}, format="json").status_code, 400)

        # Valid reopen by maker returns to COMPUTED and logs verifier + reason
        r_reopen = self.client.post(
            f"/v1/admin/payroll/runs/{run_id}/reopen",
            {"reason": "Fix missing attendance"},
            format="json",
        )
        self.assertEqual(r_reopen.status_code, 200)
        self.assertEqual(r_reopen.data["status"], "COMPUTED")
        self.assertEqual(r_reopen.data["reopened_by_id"], self.pm.id)
        self.assertEqual(r_reopen.data["previously_verified_by_id"], ba.id)
        log = PayrollStageLog.objects.filter(run_id=run_id, from_stage="VERIFIED", to_stage="COMPUTED").latest("created_at")
        self.assertIn("Fix missing attendance", log.note)
        self.assertIn("pp4_ba@autoriders.in", log.note)

        # Cannot lock while COMPUTED; must verify again
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {ba_tok}")
        self.assertEqual(self.client.post(f"/v1/admin/payroll/runs/{run_id}/lock").status_code, 409)

        # Re-run now succeeds, then verify & lock
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {pm_tok}")
        self.assertEqual(self.client.post("/v1/admin/payroll/runs", {"pay_month": 202612, "branch_id": self.b1.id}, format="json").status_code, 201)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {ba_tok}")
        with patch("apps.chauffeur_management.attendance.rulebook.ist_today", return_value=date(2027, 1, 2)):
            self.assertEqual(self.client.post(f"/v1/admin/payroll/runs/{run_id}/verify").status_code, 200)
        self.assertEqual(self.client.post(f"/v1/admin/payroll/runs/{run_id}/lock").status_code, 200)

        # LOCKED run cannot be reopened (409)
        self.assertEqual(self.client.post(f"/v1/admin/payroll/runs/{run_id}/reopen", {"reason": "too late"}, format="json").status_code, 409)

        # Locked history: editing salary effective 2026-12 (already locked) is blocked (409)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {pm_tok}")
        r_locked_edit = self.client.put(
            f"/v1/admin/payroll/salaries/{self.d_ok.id}",
            {"basic": 99999, "effective_from": "2026-12"},
            format="json",
        )
        self.assertEqual(r_locked_edit.status_code, 409)

        # Month before effective_from (2024-12) -> salary_missing=True for all drivers
        from apps.payroll_processing.services import run_monthly_payroll
        old_run = run_monthly_payroll(202412, self.b1.id, None, self.pm)
        self.assertTrue(all(li.salary_missing for li in old_run.lines.all()))


class PayrollPfAndEsicRulesTests(TestCase):
    def setUp(self):
        from datetime import date
        from apps.categories.models import RideCategory
        from apps.chauffeur_management.attendance.models import AttendanceMaster
        from apps.payroll_inputs.models import DriverSalaryPackage, TaxRegimeRule

        self.b1 = Branch.objects.create(name="PF_ESIC_BRANCH", state="Maharashtra")
        self.cat = RideCategory.objects.create(name="PF_CAT", type="Corporate", branch=self.b1, duty_hours=Decimal("9.0"))
        self.pm = User.objects.create_user(
            username="pf_pm@autoriders.in",
            email="pf_pm@autoriders.in",
            password="Password@123",
            user_type=UserType.ADMIN,
        )
        self.rule = TaxRegimeRule.objects.create(
            branch=self.b1,
            branch_state="PF_ESIC_BRANCH (Maharashtra)",
            pf_rate=Decimal("12.00"),
            pf_empr_rate=Decimal("12.00"),
            pf_wage_ceiling=Decimal("15000.00"),
            esic_rate=Decimal("0.75"),
            esic_empr_rate=Decimal("3.25"),
            esic_wage_ceiling=Decimal("21000.00"),
            esic_disabled_ceiling=Decimal("25000.00"),
            esic_min_daily_wage_exempt=Decimal("176.00"),
            pt_config={"operator": "Greater than", "threshold": 999999, "rate": 0, "gender": "All"},
            effective_from=date(2026, 1, 1),
        )
        self.AttendanceMaster = AttendanceMaster
        self.DriverSalaryPackage = DriverSalaryPackage

    def _make_driver(self, mobile: str, name: str, *, is_disabled: bool = False, doj=None):
        u = User.objects.create_user(username=mobile, mobile=mobile, password="Password@123", user_type=UserType.DRIVER)
        d = Driver.objects.create(user=u, name=name, mobile=mobile, branch=self.b1, ride_category=self.cat)
        prof = EmployeeProfile.objects.create(
            driver=d,
            pan_number_enc=encrypt_sensitive_field("ABCDE1234F"),
            bank_name="HDFC",
            bank_account_no_enc=encrypt_sensitive_field("123456789012"),
            bank_ifsc="HDFC0000123",
            pf_number_enc=encrypt_sensitive_field("MH/BAN/99999"),
            is_disabled=is_disabled,
            doj=doj,
        )
        return d, prof

    def _mark_present(self, driver, year: int, month: int, days: int, ot_hours: Decimal = Decimal("0.00")):
        from datetime import date
        for day in range(1, days + 1):
            self.AttendanceMaster.objects.create(
                driver=driver,
                branch=self.b1,
                date=date(year, month, day),
                status="overtime" if (day == 1 and ot_hours > 0) else "present",
                overtime_hours=ot_hours if day == 1 else Decimal("0.00"),
            )

    def test_pf_ceiling_and_nearest_rupee_rounding(self):
        from datetime import date
        from apps.payroll_processing.services import run_monthly_payroll

        # Driver 1: Basic 18000 -> capped at 15000 -> 12% = 1800; empr = 1800 (display only)
        d1, _ = self._make_driver("9200000001", "PF CAPPED")
        self.DriverSalaryPackage.objects.create(driver=d1, basic=Decimal("18000.00"), effective_from=date(2026, 1, 1))
        self._mark_present(d1, 2026, 4, 30)

        # Driver 2: Basic 10004 -> 12% = 1200.48 -> rounds to 1200
        d2, _ = self._make_driver("9200000002", "PF ROUND DOWN")
        self.DriverSalaryPackage.objects.create(driver=d2, basic=Decimal("10004.00"), effective_from=date(2026, 1, 1))
        self._mark_present(d2, 2026, 4, 30)

        # Driver 3: Basic 10005 -> 12% = 1200.60 -> rounds to 1201
        d3, _ = self._make_driver("9200000003", "PF ROUND UP")
        self.DriverSalaryPackage.objects.create(driver=d3, basic=Decimal("10005.00"), effective_from=date(2026, 1, 1))
        self._mark_present(d3, 2026, 4, 30)

        run = run_monthly_payroll(202604, self.b1.id, None, self.pm)
        by_d = {li.driver_id: li for li in run.lines.all()}

        li1 = by_d[d1.id]
        self.assertEqual(Decimal(str(li1.package_snapshot["breakdown"]["deductions"]["pf_emp"])), Decimal("1800"))
        self.assertEqual(Decimal(str(li1.package_snapshot["breakdown"]["deductions"]["pf_empr"])), Decimal("1800"))
        # pf_empr is display-only, not included in total_deductions
        self.assertEqual(
            li1.total_deductions,
            Decimal(str(li1.package_snapshot["breakdown"]["deductions"]["pf_emp"]))
            + Decimal(str(li1.package_snapshot["breakdown"]["deductions"]["esic_emp"])),
        )

        self.assertEqual(Decimal(str(by_d[d2.id].package_snapshot["breakdown"]["deductions"]["pf_emp"])), Decimal("1200"))
        self.assertEqual(Decimal(str(by_d[d3.id].package_snapshot["breakdown"]["deductions"]["pf_emp"])), Decimal("1201"))

    def test_esic_cycle_lock_disabled_ceiling_mid_cycle_raise_and_joiner(self):
        from datetime import date
        from apps.payroll_processing.services import run_monthly_payroll

        # d_elig: Apr gross excl OT = 20000 (<= 21000) -> eligible, raised to 24000 in May -> still eligible in May
        d_elig, p_elig = self._make_driver("9200000011", "ESIC ELIG", doj=date(2025, 1, 1))
        self.DriverSalaryPackage.objects.create(
            driver=d_elig, basic=Decimal("15000"), hra=Decimal("5000"),
            convenience=Decimal("0"), other_allowance=Decimal("0"), overtime_rate=Decimal("100"),
            effective_from=date(2026, 4, 1), effective_to=date(2026, 5, 1),
        )
        self.DriverSalaryPackage.objects.create(
            driver=d_elig, basic=Decimal("19000"), hra=Decimal("5000"),
            convenience=Decimal("0"), other_allowance=Decimal("0"), overtime_rate=Decimal("100"),
            effective_from=date(2026, 5, 1),
        )
        self._mark_present(d_elig, 2026, 4, 30)
        self._mark_present(d_elig, 2026, 5, 31, ot_hours=Decimal("10"))

        # d_inelig: Apr gross = 22000 (> 21000), not disabled -> ineligible
        d_inelig, p_inelig = self._make_driver("9200000012", "ESIC INELIG", doj=date(2025, 1, 1))
        self.DriverSalaryPackage.objects.create(
            driver=d_inelig, basic=Decimal("17000"), hra=Decimal("5000"),
            convenience=Decimal("0"), other_allowance=Decimal("0"), effective_from=date(2026, 4, 1),
        )
        self._mark_present(d_inelig, 2026, 4, 30)

        # d_dis: Apr gross = 24000 (<= 25000 disabled ceiling), is_disabled=True -> eligible
        d_dis, p_dis = self._make_driver("9200000013", "ESIC DISABLED", is_disabled=True, doj=date(2025, 1, 1))
        self.DriverSalaryPackage.objects.create(
            driver=d_dis, basic=Decimal("19000"), hra=Decimal("5000"),
            convenience=Decimal("0"), other_allowance=Decimal("0"), effective_from=date(2026, 4, 1),
        )
        self._mark_present(d_dis, 2026, 4, 30)

        # d_mid: Mid-cycle joiner on 2026-07-10 -> checked on 2026-07-01 package (20000 <= 21000) -> eligible
        d_mid, p_mid = self._make_driver("9200000014", "ESIC MID JOINER", doj=date(2026, 7, 10))
        self.DriverSalaryPackage.objects.create(
            driver=d_mid, basic=Decimal("15000"), hra=Decimal("5000"),
            convenience=Decimal("0"), other_allowance=Decimal("0"), effective_from=date(2026, 7, 1),
        )
        self._mark_present(d_mid, 2026, 7, 31)

        run_apr = run_monthly_payroll(202604, self.b1.id, None, self.pm)
        apr_lines = {li.driver_id: li for li in run_apr.lines.all()}

        p_elig.refresh_from_db()
        p_inelig.refresh_from_db()
        p_dis.refresh_from_db()
        self.assertTrue(p_elig.esic_is_eligible)
        self.assertEqual(p_elig.esic_active_until, 202609)
        self.assertFalse(p_inelig.esic_is_eligible)
        self.assertEqual(p_inelig.esic_active_until, 202609)
        self.assertTrue(p_dis.esic_is_eligible)
        self.assertEqual(apr_lines[d_inelig.id].package_snapshot["breakdown"]["deductions"]["esic_emp"], 0.0)
        self.assertGreater(apr_lines[d_dis.id].package_snapshot["breakdown"]["deductions"]["esic_emp"], 0.0)

        # May run: d_elig raised to 24000 + 1000 OT = 25000 -> still eligible for Apr-Sep cycle & deducted on 25000 incl OT
        run_may = run_monthly_payroll(202605, self.b1.id, None, self.pm)
        may_elig = run_may.lines.get(driver=d_elig)
        # 25000 * 0.75% = 187.50 -> CEIL = 188; 25000 * 3.25% = 812.50 -> CEIL = 813
        self.assertEqual(Decimal(str(may_elig.package_snapshot["breakdown"]["deductions"]["esic_emp"])), Decimal("188"))
        self.assertEqual(Decimal(str(may_elig.package_snapshot["breakdown"]["deductions"]["esic_empr"])), Decimal("813"))

        # Re-running May gives exact same eligibility
        run_may_2 = run_monthly_payroll(202605, self.b1.id, None, self.pm)
        self.assertEqual(
            run_may_2.lines.get(driver=d_elig).package_snapshot["breakdown"]["deductions"]["esic_emp"],
            188.0,
        )

        # July run: mid-cycle joiner locked until 202609
        run_jul = run_monthly_payroll(202607, self.b1.id, None, self.pm)
        p_mid.refresh_from_db()
        self.assertTrue(p_mid.esic_is_eligible)
        self.assertEqual(p_mid.esic_active_until, 202609)
        self.assertGreater(run_jul.lines.get(driver=d_mid).package_snapshot["breakdown"]["deductions"]["esic_emp"], 0.0)

    def test_esic_daily_wage_exemption_and_ceil_rounding(self):
        from datetime import date
        from apps.payroll_processing.services import run_monthly_payroll

        # 30 days in April:
        # Driver A: basic 5280 -> 30/30 paid -> avg daily wage = 5280/30 = 176.00 <= 176 -> emp=0, empr=ceil(5280*3.25%=171.6)=172
        d_exempt, _ = self._make_driver("9200000021", "ESIC LOW EXEMPT")
        self.DriverSalaryPackage.objects.create(
            driver=d_exempt, basic=Decimal("5280.00"),
            hra=Decimal("0"), convenience=Decimal("0"), other_allowance=Decimal("0"),
            effective_from=date(2026, 1, 1),
        )
        self._mark_present(d_exempt, 2026, 4, 30)

        # Driver B: basic 5310 -> 30/30 paid -> avg daily wage = 5310/30 = 177.00 > 176 -> emp=ceil(5310*0.75%=39.825)=40
        d_above, _ = self._make_driver("9200000022", "ESIC ABOVE EXEMPT")
        self.DriverSalaryPackage.objects.create(
            driver=d_above, basic=Decimal("5310.00"),
            hra=Decimal("0"), convenience=Decimal("0"), other_allowance=Decimal("0"),
            effective_from=date(2026, 1, 1),
        )
        self._mark_present(d_above, 2026, 4, 30)

        run = run_monthly_payroll(202604, self.b1.id, None, self.pm)
        by_d = {li.driver_id: li for li in run.lines.all()}

        li_ex = by_d[d_exempt.id]
        self.assertEqual(Decimal(str(li_ex.package_snapshot["breakdown"]["deductions"]["esic_emp"])), Decimal("0"))
        self.assertEqual(Decimal(str(li_ex.package_snapshot["breakdown"]["deductions"]["esic_empr"])), Decimal("172"))

        li_ab = by_d[d_above.id]
        self.assertEqual(Decimal(str(li_ab.package_snapshot["breakdown"]["deductions"]["esic_emp"])), Decimal("40"))
        self.assertEqual(Decimal(str(li_ab.package_snapshot["breakdown"]["deductions"]["esic_empr"])), Decimal("173"))

        # Locking run prevents reprocessing
        run.status = PayrollRunStatus.LOCKED
        run.save(update_fields=["status"])
        with self.assertRaises(ValueError):
            run_monthly_payroll(202604, self.b1.id, None, self.pm)


class PayrollSal2TaxRuleTests(TestCase):
    def setUp(self):
        from datetime import date
        from apps.categories.models import RideCategory
        from apps.chauffeur_management.attendance.models import AttendanceMaster
        from apps.payroll_inputs.models import DriverSalaryPackage, TaxRegimeRule

        self.client = APIClient()
        self.b_ok = Branch.objects.create(name="SAL2_OK", state="Maharashtra")
        self.b_missing = Branch.objects.create(name="SAL2_MISSING", state="Gujarat")
        self.b_dup = Branch.objects.create(name="SAL2_DUP", state="Karnataka")
        self.cat_ok = RideCategory.objects.create(name="SAL2_C1", type="Corporate", branch=self.b_ok, duty_hours=Decimal("9.0"))
        self.cat_miss = RideCategory.objects.create(name="SAL2_C2", type="Corporate", branch=self.b_missing, duty_hours=Decimal("9.0"))
        self.cat_dup = RideCategory.objects.create(name="SAL2_C3", type="Corporate", branch=self.b_dup, duty_hours=Decimal("9.0"))

        self.pm = User.objects.create_user(
            username="sal2_pm@autoriders.in", email="sal2_pm@autoriders.in", password="Password@123", user_type=UserType.ADMIN
        )
        self.pm.groups.add(Group.objects.get(name="super_admin"))
        AdminProfile.objects.create(user=self.pm, name="SAL2 SA", branch=self.b_ok)

        self.rule_ok = TaxRegimeRule.objects.create(
            branch=self.b_ok,
            branch_state="SAL2_OK (Maharashtra)",
            pf_rate=Decimal("12.00"),
            pf_empr_rate=Decimal("12.00"),
            pf_base="Basic",
            esic_rate=Decimal("0.75"),
            esic_empr_rate=Decimal("3.25"),
            esic_base="Gross",
            pt_slabs=[
                {"min_inr": 0, "max_inr": 10000, "amount_inr": 0, "feb_amount_inr": None, "gender": "male"},
                {"min_inr": 10001, "max_inr": None, "amount_inr": 200, "feb_amount_inr": 300, "gender": "male"},
                {"min_inr": 0, "max_inr": None, "amount_inr": 0, "feb_amount_inr": None, "gender": "female"},
            ],
            effective_from=date(2026, 1, 1),
        )
        # Rule on b_dup uses Net base + unconverted legacy percentage PT (no pt_slabs)
        TaxRegimeRule.objects.create(
            branch=self.b_dup,
            branch_state="SAL2_DUP_NET",
            pf_base="Net",
            esic_base="Gross",
            pt_config={"operator": "Greater than", "threshold": 7500, "rate": 2.0, "gender": "Male"},
            pt_slabs=[],
            effective_from=date(2026, 1, 1),
        )

        # Drivers
        def _mk(mob, name, branch, cat, gender):
            u = User.objects.create_user(username=mob, mobile=mob, password="Password@123", user_type=UserType.DRIVER)
            d = Driver.objects.create(user=u, name=name, mobile=mob, branch=branch, ride_category=cat)
            EmployeeProfile.objects.create(
                driver=d,
                gender=gender,
                pan_number_enc=encrypt_sensitive_field("ABCDE1234F"),
                bank_name="HDFC",
                bank_account_no_enc=encrypt_sensitive_field("123456789012"),
                bank_ifsc="HDFC0000123",
                pf_number_enc=encrypt_sensitive_field("MH/BAN/12345"),
            )
            DriverSalaryPackage.objects.create(
                driver=d, basic=Decimal("15000"), hra=Decimal("0"), convenience=Decimal("0"),
                other_allowance=Decimal("0"), effective_from=date(2026, 1, 1),
            )
            for day in range(1, 29):
                AttendanceMaster.objects.create(driver=d, branch=branch, date=date(2026, 2, day), status="present")
            return d

        self.d_male = _mk("9400000001", "SAL2 MALE", self.b_ok, self.cat_ok, "Male")
        self.d_nogender = _mk("9400000002", "SAL2 NOGENDER", self.b_ok, self.cat_ok, "")
        self.d_missing_rule = _mk("9400000003", "SAL2 NO RULE", self.b_missing, self.cat_miss, "Male")
        self.d_dup_rule = _mk("9400000004", "SAL2 DUP RULE", self.b_dup, self.cat_dup, "Male")

    def test_pt_slabs_net_rejection_duplicates_and_missing_gender_or_rule(self):
        from datetime import date
        from apps.payroll_processing.services import run_monthly_payroll

        tok = self.client.post(
            "/v1/admin/auth/login", {"email": "sal2_pm@autoriders.in", "password": "Password@123"}, format="json"
        ).json()["access_token"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {tok}")

        # Reject Net base
        bad_base = self.client.patch(
            f"/v1/admin/payroll/tax-rules/{self.rule_ok.id}",
            {"pf": {"base": "Net"}, "effective_from": "2026-01"},
            format="json",
        )
        self.assertEqual(bad_base.status_code, 400)

        # Reject overlapping PT slabs
        bad_slabs = self.client.patch(
            f"/v1/admin/payroll/tax-rules/{self.rule_ok.id}",
            {
                "pt_slabs": [
                    {"min_inr": 0, "max_inr": 10000, "amount_inr": 0, "gender": "all"},
                    {"min_inr": 9000, "max_inr": 20000, "amount_inr": 200, "gender": "male"},
                ],
                "effective_from": "2026-01",
            },
            format="json",
        )
        self.assertEqual(bad_slabs.status_code, 400)

        # DB exclusion constraint blocks duplicate active rules for the same branch
        from apps.payroll_inputs.models import TaxRegimeRule
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                TaxRegimeRule.objects.create(
                    branch=self.b_ok, branch_state="DUP", effective_from=date(2026, 1, 1)
                )

        # GET lists net_base_rules
        rules_get = self.client.get("/v1/admin/payroll/tax-rules?effective_from=2026-02")
        self.assertEqual(rules_get.status_code, 200)
        self.assertEqual(len(rules_get.data["net_base_rules"]), 1)

        # Run Feb 2026 payroll (global):
        run = run_monthly_payroll(202602, None, None, self.pm)
        by_d = {li.driver_id: li for li in run.lines.all()}

        # Male driver gets Feb PT = 300, PF EMPR display-only
        li_m = by_d[self.d_male.id]
        self.assertFalse(li_m.tax_rule_missing)
        self.assertEqual(Decimal(str(li_m.package_snapshot["breakdown"]["deductions"]["pt"])), Decimal("300"))
        self.assertEqual(Decimal(str(li_m.package_snapshot["breakdown"]["deductions"]["pf_empr"])), Decimal("1800"))

        # Missing gender, missing branch rule, and duplicate branch rule -> tax_rule_missing=True, null money fields
        for d in (self.d_nogender, self.d_missing_rule, self.d_dup_rule):
            li = by_d[d.id]
            self.assertTrue(li.tax_rule_missing)
            self.assertIsNone(li.net_pay)
            self.assertIsNone(li.total_gross_payout)
        self.assertTrue(by_d[self.d_nogender.id].attendance_snapshot.get("gender_missing"))
        self.assertEqual(run.total_net_pay, li_m.net_pay)

        # Past month (2026-01) is rejected as read-only
        past_save = self.client.patch(
            f"/v1/admin/payroll/tax-rules/{self.rule_ok.id}",
            {"pt": {"frequency": "Monthly", "extra_month": "March"}, "effective_from": "2026-01"},
            format="json",
        )
        self.assertEqual(past_save.status_code, 409)

        # Save PT frequency, extra_month="March", and Male/Female/Disabled slabs from current month, reload, and run March 2027 payroll
        pt_save = self.client.patch(
            f"/v1/admin/payroll/tax-rules/{self.rule_ok.id}",
            {
                "pt": {"frequency": "Monthly", "extra_month": "March"},
                "pt_slabs": [
                    {"min_inr": 0, "max_inr": 10000, "amount_inr": 0, "feb_amount_inr": None, "gender": "male"},
                    {"min_inr": 10001, "max_inr": None, "amount_inr": 200, "feb_amount_inr": 350, "gender": "male"},
                    {"min_inr": 0, "max_inr": None, "amount_inr": 0, "feb_amount_inr": 0, "gender": "disabled"},
                ],
                "effective_from": "2026-12",
            },
            format="json",
        )
        self.assertEqual(pt_save.status_code, 200)
        self.assertEqual(pt_save.data["pt"]["extra_month"], "March")
        self.assertEqual(len(pt_save.data["pt_slabs"]), 3)

        from apps.chauffeur_management.attendance.models import AttendanceMaster
        for day in range(1, 26):
            AttendanceMaster.objects.create(
                driver=self.d_male,
                branch=self.b_ok,
                date=date(2027, 3, day),
                status="present",
            )

        run_mar = run_monthly_payroll(202703, self.b_ok.id, None, self.pm)
        li_mar_m = run_mar.lines.get(driver=self.d_male)
        self.assertEqual(Decimal(str(li_mar_m.package_snapshot["breakdown"]["deductions"]["pt"])), Decimal("350"))


class PayrollOt3WorkedOffdayTests(TestCase):
    def setUp(self):
        from datetime import date, datetime, timezone as dt_timezone
        from apps.categories.models import RideCategory
        from apps.chauffeur_management.attendance.models import AttendanceMaster, HolidayList
        from apps.chauffeur_management.attendance.rulebook import FLAG_SHORTFALL, IST, evaluate_driver_day_attendance
        from apps.chauffeur_management.leave.models import OffdayAllowanceRule
        from apps.payroll_inputs.models import DriverSalaryPackage, TaxRegimeRule
        from apps.shifts.models import ShiftPunch, ShiftStatus

        self.client = APIClient()
        self.b1 = Branch.objects.create(name="OT3_B1", state="Maharashtra")
        self.b2 = Branch.objects.create(name="OT3_B2", state="Delhi")
        self.cat1 = RideCategory.objects.create(name="OT3_C1_9H", type="Corporate", branch=self.b1, duty_hours=Decimal("9.0"))
        self.cat2 = RideCategory.objects.create(name="OT3_C2_8H", type="Corporate", branch=self.b2, duty_hours=Decimal("8.0"))

        self.sa = User.objects.create_user(
            username="ot3_sa@autoriders.in", email="ot3_sa@autoriders.in", password="Password@123", user_type=UserType.ADMIN
        )
        self.sa.groups.add(Group.objects.get(name="super_admin"))
        AdminProfile.objects.create(user=self.sa, name="OT3 SA", branch=self.b1)

        self.ba1 = User.objects.create_user(
            username="ot3_ba1@autoriders.in", email="ot3_ba1@autoriders.in", password="Password@123", user_type=UserType.ADMIN
        )
        self.ba1.groups.add(Group.objects.get(name="branch_admin"))
        ba1_prof = AdminProfile.objects.create(user=self.ba1, name="OT3 BA1", branch=self.b1)
        AdminBranchScope.objects.create(admin_profile=ba1_prof, branch=self.b1)

        for b, st in ((self.b1, "OT3_B1"), (self.b2, "OT3_B2")):
            TaxRegimeRule.objects.create(
                branch=b,
                branch_state=st,
                pf_rate=Decimal("12.00"),
                pf_wage_ceiling=Decimal("15000.00"),
                esic_rate=Decimal("0.75"),
                esic_empr_rate=Decimal("3.25"),
                esic_wage_ceiling=Decimal("21000.00"),
                effective_from=date(2026, 1, 1),
            )

        # B1 has offday_special_allowance = 500; B2 has none set
        OffdayAllowanceRule.objects.create(
            branch=self.b1, offday_special_allowance=Decimal("500.00"), effective_from=date(2026, 1, 1)
        )

        # National holiday on 2026-08-15 (Saturday)
        HolidayList.objects.create(date=date(2026, 8, 15), name="Independence Day", is_national=True)

        def _mk(mob, name, branch, cat):
            u = User.objects.create_user(username=mob, mobile=mob, password="Password@123", user_type=UserType.DRIVER)
            d = Driver.objects.create(user=u, name=name, mobile=mob, branch=branch, ride_category=cat)
            EmployeeProfile.objects.create(
                driver=d,
                gender="Male",
                pan_number_enc=encrypt_sensitive_field("ABCDE1234F"),
                bank_name="HDFC",
                bank_account_no_enc=encrypt_sensitive_field("123456789012"),
                bank_ifsc="HDFC0000123",
                pf_number_enc=encrypt_sensitive_field("MH/BAN/12345"),
            )
            DriverSalaryPackage.objects.create(
                driver=d,
                basic=Decimal("15500.00"),
                hra=Decimal("0.00"),
                convenience=Decimal("0.00"),
                other_allowance=Decimal("0.00"),
                overtime_rate=Decimal("100.00"),
                effective_from=date(2026, 1, 1),
            )
            return d

        self.d1 = _mk("9500000001", "OT3 HOLIDAY 6H", self.b1, self.cat1)
        self.d2 = _mk("9500000002", "OT3 WO 10H", self.b2, self.cat2)

        # d1 works 6 hours on 2026-08-15 (holiday, normal duty 9h) -> NO shortfall, 0 OT
        ShiftPunch.objects.create(
            driver=self.d1,
            business_date=date(2026, 8, 15),
            shift_no=1,
            punch_in_at=datetime(2026, 8, 15, 9, 0, tzinfo=IST).astimezone(dt_timezone.utc),
            punch_out_at=datetime(2026, 8, 15, 15, 0, tzinfo=IST).astimezone(dt_timezone.utc),
            status=ShiftStatus.CLOSED,
        )
        m1 = evaluate_driver_day_attendance(self.d1, date(2026, 8, 15))
        self.assertEqual(m1.status, "present")
        self.assertTrue(m1.worked_on_offday)
        self.assertFalse(m1.flag_mask & FLAG_SHORTFALL)
        self.assertEqual(m1.overtime_hours, Decimal("0.00"))

        # d2 works 10 hours on 2026-08-16 (Sunday weekly off, normal duty 8h) -> 2h OT (not 10h)
        ShiftPunch.objects.create(
            driver=self.d2,
            business_date=date(2026, 8, 16),
            shift_no=1,
            punch_in_at=datetime(2026, 8, 16, 8, 0, tzinfo=IST).astimezone(dt_timezone.utc),
            punch_out_at=datetime(2026, 8, 16, 18, 0, tzinfo=IST).astimezone(dt_timezone.utc),
            status=ShiftStatus.CLOSED,
        )
        m2 = evaluate_driver_day_attendance(self.d2, date(2026, 8, 16))
        self.assertEqual(m2.status, "overtime")
        self.assertTrue(m2.worked_on_offday)
        self.assertEqual(m2.overtime_hours, Decimal("2.00"))

    def test_offday_pay_allowances_pf_esic_and_cap_and_config_scope(self):
        from datetime import date
        from apps.chauffeur_management.attendance.models import AttendanceMaster
        from apps.payroll_processing.services import run_monthly_payroll

        # One day pay = 15500 / 31 = 500.00
        run = run_monthly_payroll(202608, None, None, self.sa)
        by_d = {li.driver_id: li for li in run.lines.all()}

        # d1: paid_days=31 (unmarked days not deducted), extra_days=1, extra_days_amount=500, offday_allowance=500 -> extra_total=1000
        li1 = by_d[self.d1.id]
        self.assertEqual(li1.attendance_snapshot["paid_days"], 31.0)
        self.assertEqual(li1.attendance_snapshot["extra_days"], 1)
        self.assertFalse(li1.attendance_snapshot["offday_allowance_missing"])
        self.assertEqual(Decimal(str(li1.package_snapshot["breakdown"]["allowances"]["extra_days_amount"])), Decimal("500"))
        self.assertEqual(Decimal(str(li1.package_snapshot["breakdown"]["allowances"]["offday_allowance"])), Decimal("500"))
        self.assertEqual(li1.extra_allowances_total, Decimal("1000.00"))
        # PF is only on basic capped at 15000 (15000 * 12% = 1800), NOT on extra_days_amount
        self.assertEqual(Decimal(str(li1.package_snapshot["breakdown"]["deductions"]["pf_emp"])), Decimal("1800"))
        # ESIC is on total_gross including extra day pay (15500 + 1000 = 16500; ceil(16500 * 0.75% = 123.75) = 124)
        self.assertEqual(Decimal(str(li1.package_snapshot["breakdown"]["deductions"]["esic_emp"])), Decimal("124"))

        # d2: B2 has no offday allowance -> offday_allowance=0, offday_allowance_missing=True, OT=200
        li2 = by_d[self.d2.id]
        self.assertEqual(li2.total_ot, Decimal("200.00"))
        self.assertEqual(li2.extra_allowances_total, Decimal("500.00"))
        self.assertTrue(li2.attendance_snapshot["offday_allowance_missing"])

        # Cap breach: mark 7 worked_on_offday rows in Aug 2026 (only 5 Sundays + 1 holiday = 6 off-days)
        for day in (1, 2, 3, 4, 5, 6):
            AttendanceMaster.objects.create(
                driver=self.d1, branch=self.b1, date=date(2026, 8, day), status="present", worked_on_offday=True
            )
        run_cap = run_monthly_payroll(202608, self.b1.id, None, self.sa)
        li_cap = run_cap.lines.get(driver=self.d1)
        self.assertTrue(li_cap.attendance_snapshot["offday_cap_breach"])
        self.assertEqual(li_cap.extra_allowances_total, Decimal("0.00"))

        # Leave config API: branch_admin can update own branch, refused (403) on other branch, negative rejected (400)
        tok = self.client.post(
            "/v1/admin/auth/login", {"email": "ot3_ba1@autoriders.in", "password": "Password@123"}, format="json"
        ).json()["access_token"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {tok}")
        self.assertEqual(
            self.client.put("/v1/admin/leave-config", {"branch_id": self.b2.id, "offday_special_allowance": 300}, format="json").status_code,
            403,
        )
        self.assertEqual(
            self.client.put("/v1/admin/leave-config", {"branch_id": self.b1.id, "offday_special_allowance": -10}, format="json").status_code,
            400,
        )
        ok = self.client.put(
            "/v1/admin/leave-config",
            {"branch_id": self.b1.id, "offday_special_allowance": 650, "effective_from": "2026-09"},
            format="json",
        )
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(ok.data["offday_special_allowance"], 650.0)


class EsicStatutoryTestCases(TestCase):
    def setUp(self):
        from datetime import date
        from apps.categories.models import RideCategory
        from apps.chauffeur_management.attendance.models import AttendanceMaster
        from apps.chauffeur_management.leave.models import DriverLeave, LeaveDurationType, LeaveStatus
        from apps.payroll_inputs.models import DriverSalaryPackage, TaxRegimeRule

        self.b = Branch.objects.create(name="ESIC_TC_BRANCH", state="Maharashtra")
        self.cat = RideCategory.objects.create(name="ESIC_TC_CAT", type="Corporate", branch=self.b, duty_hours=Decimal("9.0"))
        self.pm = User.objects.create_user(
            username="esic_tc_pm@autoriders.in", email="esic_tc_pm@autoriders.in", password="Password@123", user_type=UserType.ADMIN
        )
        TaxRegimeRule.objects.create(
            branch=self.b,
            branch_state="ESIC_TC_BRANCH (Maharashtra)",
            pf_rate=Decimal("12.00"),
            esic_rate=Decimal("0.75"),
            esic_empr_rate=Decimal("3.25"),
            esic_wage_ceiling=Decimal("21000.00"),
            esic_disabled_ceiling=Decimal("25000.00"),
            esic_min_daily_wage_exempt=Decimal("176.00"),
            effective_from=date(2026, 1, 1),
        )
        self.AttendanceMaster = AttendanceMaster
        self.DriverLeave = DriverLeave
        self.LeaveDurationType = LeaveDurationType
        self.LeaveStatus = LeaveStatus
        self.DriverSalaryPackage = DriverSalaryPackage

    def _mk_driver(self, mobile: str, name: str, basic: Decimal):
        from datetime import date
        u = User.objects.create_user(username=mobile, mobile=mobile, password="Password@123", user_type=UserType.DRIVER)
        d = Driver.objects.create(user=u, name=name, mobile=mobile, branch=self.b, ride_category=self.cat)
        p = EmployeeProfile.objects.create(
            driver=d,
            gender="Male",
            pan_number_enc=encrypt_sensitive_field("ABCDE1234F"),
            bank_name="HDFC",
            bank_account_no_enc=encrypt_sensitive_field("123456789012"),
            bank_ifsc="HDFC0000123",
            pf_number_enc=encrypt_sensitive_field("MH/BAN/12345"),
        )
        self.DriverSalaryPackage.objects.create(
            driver=d,
            basic=basic,
            hra=Decimal("0.00"),
            convenience=Decimal("0.00"),
            other_allowance=Decimal("0.00"),
            effective_from=date(2026, 1, 1),
        )
        return d, p

    def test_all_seven_esic_cases_and_auto_recalc_on_present_entry(self):
        from datetime import date
        from apps.payroll_processing.services import recalculate_unlocked_payroll_for_driver_month, run_monthly_payroll

        # 1. 5270/month (170/day), Dec 2026 -> wages 5270, emp 0, empr 172
        d1, _ = self._mk_driver("9600000001", "TC1 5270 MONTH", Decimal("5270.00"))
        # 2. 15500/month (500/day), Dec 2026, 2 absences -> wages 14500, emp 109, empr 472
        d2, _ = self._mk_driver("9600000002", "TC2 15500 2ABS", Decimal("15500.00"))
        for day in (1, 2):
            self.AttendanceMaster.objects.create(driver=d2, branch=self.b, date=date(2026, 12, day), status="absent")
        # 3. 15500/month, Dec 2026, 3 half days -> wages 15000, emp 113, empr 488
        d3, _ = self._mk_driver("9600000003", "TC3 15500 3HALF", Decimal("15500.00"))
        for day in (1, 2, 3):
            self.DriverLeave.objects.create(
                driver=d3,
                from_date=date(2026, 12, day),
                to_date=date(2026, 12, day),
                days=Decimal("0.5"),
                duration_type=self.LeaveDurationType.FIRST_HALF,
                status=self.LeaveStatus.PENDING,
            )
        # 4. 23250/month, Dec 2026 -> not covered
        d4, _ = self._mk_driver("9600000004", "TC4 23250 FULL", Decimal("23250.00"))
        # 5. 21000/month, Dec 2026, 4 absences -> covered (21000 <= 21000)
        d5, _ = self._mk_driver("9600000005", "TC5 21000 4ABS", Decimal("21000.00"))
        for day in (1, 2, 3, 4):
            self.AttendanceMaster.objects.create(driver=d5, branch=self.b, date=date(2026, 12, day), status="absent")
        # 7. 21,000/month, Dec 2026 -> emp 158, empr 683
        d7, _ = self._mk_driver("9600000007", "TC7 21000 MONTH", Decimal("21000.00"))

        run_dec = run_monthly_payroll(202612, self.b.id, None, self.pm)
        by_dec = {li.driver_id: li.package_snapshot["breakdown"]["esic"] for li in run_dec.lines.all()}

        self.assertEqual((by_dec[d1.id]["total_wages"], by_dec[d1.id]["employee_share"], by_dec[d1.id]["employer_share"]), (5270.0, 0.0, 172.0))
        self.assertEqual((by_dec[d2.id]["total_wages"], by_dec[d2.id]["employee_share"], by_dec[d2.id]["employer_share"]), (14500.0, 109.0, 472.0))
        self.assertEqual((by_dec[d3.id]["total_wages"], by_dec[d3.id]["employee_share"], by_dec[d3.id]["employer_share"]), (15000.0, 113.0, 488.0))
        self.assertFalse(by_dec[d4.id]["covered"])
        self.assertEqual((by_dec[d4.id]["employee_share"], by_dec[d4.id]["employer_share"]), (0.0, 0.0))
        self.assertTrue(by_dec[d5.id]["covered"])
        self.assertTrue(by_dec[d7.id]["covered"])
        self.assertEqual((by_dec[d7.id]["employee_share"], by_dec[d7.id]["employer_share"]), (158.0, 683.0))

        # 6. 18,000/month, Nov 2026, 3 absences -> wages 16200, emp 122, empr 527
        d6, _ = self._mk_driver("9600000006", "TC6 18000 NOV 3ABS", Decimal("18000.00"))
        for day in (1, 2, 3):
            self.AttendanceMaster.objects.create(driver=d6, branch=self.b, date=date(2026, 11, day), status="absent")
        run_nov = run_monthly_payroll(202611, self.b.id, None, self.pm)
        esic6 = run_nov.lines.get(driver=d6).package_snapshot["breakdown"]["esic"]
        self.assertEqual((esic6["total_wages"], esic6["employee_share"], esic6["employer_share"]), (16200.0, 122.0, 527.0))

        # Auto-recalculation when a later "present" entry replaces an absence on an unlocked run
        self.AttendanceMaster.objects.filter(driver=d2, date=date(2026, 12, 1)).update(status="present")
        recalculate_unlocked_payroll_for_driver_month(d2.id, date(2026, 12, 1))
        esic2_after = run_dec.lines.get(driver=d2).package_snapshot["breakdown"]["esic"]
        self.assertEqual(esic2_after["working_days"], 30)
        self.assertEqual(esic2_after["total_wages"], 15000.0)
        self.assertEqual(esic2_after["employee_share"], 113.0)


class SharedWorkingDaysAndLeaveTrackerTests(TestCase):
    def setUp(self):
        from apps.accounts.models import Branch, AdminProfile, User, UserType
        from apps.categories.models import RideCategory
        from apps.drivers.models import Driver
        from apps.chauffeur_management.attendance.models import AttendanceMaster
        from apps.chauffeur_management.leave.models import DriverLeave, LeaveDurationType, LeaveStatus

        self.AttendanceMaster = AttendanceMaster
        self.DriverLeave = DriverLeave
        self.LeaveDurationType = LeaveDurationType
        self.LeaveStatus = LeaveStatus

        self.client = APIClient()
        self.b = Branch.objects.create(name="WDAY_BRANCH", is_active=True)
        self.cat = RideCategory.objects.create(name="WDAY_CAT", branch=self.b, is_active=True)
        self.sa_user = User.objects.create_user(
            username="wday_sa@autoriders.in",
            email="wday_sa@autoriders.in",
            password="Password@123",
            user_type=UserType.ADMIN,
        )
        self.sa_user.groups.add(Group.objects.get(name="super_admin"))
        AdminProfile.objects.create(user=self.sa_user)

        u = User.objects.create_user(username="9700000001", mobile="9700000001", password="Password@123", user_type=UserType.DRIVER)
        self.drv = Driver.objects.create(user=u, name="WDAY DRIVER", mobile="9700000001", branch=self.b, ride_category=self.cat)

    def test_shared_working_days_and_leave_tracker_availed(self):
        from datetime import date
        from apps.core.working_days import compute_working_days_and_leave_summary

        # Dec 2026 (31 days):
        # - Dec 1, 2: absent WITH approved leave -> NOT deducted, counts as 2 availed leave days
        # - Dec 3: absent WITHOUT approved leave -> deducted (1), NOT counted in availed
        # - Dec 4, 5, 6: unapproved half_day -> floor(3/2) = 1 deducted
        # - Dec 7: holiday -> NOT deducted
        # - Rest unmarked -> NOT deducted
        self.DriverLeave.objects.create(
            driver=self.drv,
            from_date=date(2026, 12, 1),
            to_date=date(2026, 12, 2),
            leave_type="CL",
            duration_type=self.LeaveDurationType.FULL_DAY,
            days=Decimal("2.0"),
            status=self.LeaveStatus.APPROVED,
        )
        for day in (1, 2, 3):
            self.AttendanceMaster.objects.create(driver=self.drv, branch=self.b, date=date(2026, 12, day), status="absent")
        for day in (4, 5, 6):
            self.AttendanceMaster.objects.create(driver=self.drv, branch=self.b, date=date(2026, 12, day), status="half_day")
        self.AttendanceMaster.objects.create(driver=self.drv, branch=self.b, date=date(2026, 12, 7), status="holiday")

        summary = compute_working_days_and_leave_summary(
            period_start=date(2026, 12, 1),
            period_end=date(2026, 12, 31),
            att_rows=list(self.AttendanceMaster.objects.filter(driver=self.drv)),
            leave_rows=list(self.DriverLeave.objects.filter(driver=self.drv)),
        )
        # 31 - 1 unapproved absent - floor(3/2)=1 = 29 working days
        self.assertEqual(summary["working_days"], 29)
        self.assertEqual(summary["deducted_days"], 2)
        self.assertEqual(summary["availed_leave_days"], 2.0)

        tok = self.client.post(
            "/v1/admin/auth/login", {"email": "wday_sa@autoriders.in", "password": "Password@123"}, format="json"
        ).json()["access_token"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {tok}")
        res = self.client.get(f"/v1/admin/leaves/employee?year=2026&branch_id={self.b.id}")
        self.assertEqual(res.status_code, 200)
        row = next(x for x in res.data["items"] if x["driver_id"] == self.drv.id)
        self.assertEqual(row["granted"], 2.0)
        self.assertEqual(row["availed"], 2.0)
        self.assertEqual(row["leave_deduction"], 2.0)

    def test_monthly_worker_days_pay_and_salary_api(self):
        from datetime import date
        from apps.payroll_inputs.models import TaxRegimeRule
        from apps.payroll_processing.services import run_monthly_payroll

        TaxRegimeRule.objects.create(
            branch=self.b,
            branch_state="WDAY_STATE",
            pf_base="Basic",
            esic_base="Gross",
            pt_slabs=[{"min_inr": 0, "max_inr": None, "amount_inr": 0, "feb_amount_inr": None, "gender": "all"}],
            effective_from=date(2026, 1, 1),
        )
        tok = self.client.post(
            "/v1/admin/auth/login", {"email": "wday_sa@autoriders.in", "password": "Password@123"}, format="json"
        ).json()["access_token"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {tok}")

        # Set monthly basic=15500 via Salary API (past month rejected, current month accepted)
        r_past = self.client.put(
            f"/v1/admin/payroll/salaries/{self.drv.id}",
            {"basic": 15500, "effective_from": "2026-01"},
            format="json",
        )
        self.assertEqual(r_past.status_code, 409)

        r_put = self.client.put(
            f"/v1/admin/payroll/salaries/{self.drv.id}",
            {"basic": 15500, "hra": 0, "convenience": 0, "other_allowance": 0, "effective_from": "2026-12"},
            format="json",
        )
        self.assertEqual(r_put.status_code, 200)
        self.assertNotIn("wage_type", r_put.data)

        # 2 unapproved absences in Dec 2026 (31 days) -> 29 working days -> days_pay = 15500 * 29 / 31 = 14500
        self.AttendanceMaster.objects.create(driver=self.drv, branch=self.b, date=date(2026, 12, 1), status="absent")
        self.AttendanceMaster.objects.create(driver=self.drv, branch=self.b, date=date(2026, 12, 2), status="absent")

        run = run_monthly_payroll(202612, self.b.id, None, self.sa_user)
        li = run.lines.get(driver=self.drv)
        self.assertEqual(li.days_pay, Decimal("14500.00"))

    def test_esic_history_earlier_month_does_not_pick_up_later_coverage(self):
        from datetime import date
        from apps.drivers.models import EmployeeProfile
        from apps.payroll_inputs.models import DriverSalaryPackage, TaxRegimeRule
        from apps.payroll_processing.services import run_monthly_payroll

        TaxRegimeRule.objects.create(
            branch=self.b,
            branch_state="WDAY_STATE",
            pf_base="Basic",
            esic_base="Gross",
            esic_wage_ceiling=Decimal("21000.00"),
            pt_slabs=[{"min_inr": 0, "max_inr": None, "amount_inr": 0, "feb_amount_inr": None, "gender": "all"}],
            effective_from=date(2026, 1, 1),
        )
        EmployeeProfile.objects.create(driver=self.drv, doj=date(2026, 1, 1), gender="Male")
        DriverSalaryPackage.objects.create(
            driver=self.drv,
            basic=Decimal("20000.00"),
            hra=Decimal("0.00"),
            convenience=Decimal("0.00"),
            other_allowance=Decimal("0.00"),
            effective_from=date(2026, 1, 1),
        )
        # Covered in Jul 2026 (20000 <= 21000) -> covered_from_ym = 202607
        run_jul = run_monthly_payroll(202607, self.b.id, None, self.sa_user)
        self.assertTrue(run_jul.lines.get(driver=self.drv).package_snapshot["breakdown"]["esic"]["covered"])
        self.drv.sensitive_profile.refresh_from_db()
        self.assertEqual(
            self.drv.sensitive_profile.esic_period_history.get("202609"),
            {"covered": True, "covered_from_ym": 202607},
        )
        # Salary raised to 25000 in Aug 2026 -> stays covered in Aug (202607 < 202608)
        DriverSalaryPackage.objects.filter(driver=self.drv).update(effective_to=date(2026, 8, 1))
        DriverSalaryPackage.objects.create(
            driver=self.drv,
            basic=Decimal("25000.00"),
            hra=Decimal("0.00"),
            convenience=Decimal("0.00"),
            other_allowance=Decimal("0.00"),
            effective_from=date(2026, 8, 1),
        )
        run_aug = run_monthly_payroll(202608, self.b.id, None, self.sa_user)
        self.assertTrue(run_aug.lines.get(driver=self.drv).package_snapshot["breakdown"]["esic"]["covered"])

    def test_loan_fixes_ln2_ln3_ln4_draft_rerun_stopped_insufficient_gross_and_lock(self):
        from datetime import date
        from apps.accounts.models import AdminProfile, User, UserType
        from django.contrib.auth.models import Group
        from apps.payroll_inputs.models import (
            DriverLoan,
            DriverSalaryPackage,
            HoldStatus,
            InstallmentStatus,
            LoanStatus,
            SalaryHold,
            TaxRegimeRule,
        )
        from apps.payroll_inputs.services import generate_loan_schedule
        from apps.payroll_processing.services import run_monthly_payroll

        # LN-4: generate_loan_schedule rejects invalid installments / principal
        bad_loan = DriverLoan(driver=self.drv, loan_code="LN-BAD", principal=Decimal("0.00"), installments=0, disbursed_at=date(2026, 1, 1))
        with self.assertRaises(ValueError):
            generate_loan_schedule(bad_loan)

        TaxRegimeRule.objects.create(
            branch=self.b,
            branch_state="WDAY_STATE",
            pf_base="Basic",
            esic_base="Gross",
            pt_slabs=[{"min_inr": 0, "max_inr": None, "amount_inr": 0, "feb_amount_inr": None, "gender": "all"}],
            effective_from=date(2026, 1, 1),
        )
        DriverSalaryPackage.objects.create(
            driver=self.drv,
            basic=Decimal("20000.00"),
            hra=Decimal("0.00"),
            convenience=Decimal("0.00"),
            other_allowance=Decimal("0.00"),
            effective_from=date(2026, 1, 1),
        )
        loan = DriverLoan.objects.create(
            driver=self.drv,
            loan_code="LN-TEST-1",
            principal=Decimal("25000.00"),
            interest_rate=Decimal("6.00"),
            installments=10,
            monthly_emi=Decimal("0.00"),
            balance_amount=Decimal("25000.00"),
            disbursed_at=date(2026, 11, 1),
        )
        generate_loan_schedule(loan)
        self.assertEqual(loan.monthly_emi, Decimal("2569.26"))

        # LN-3: Stop Salary -> loan EMI is skipped (0) and NOT marked DEDUCTED
        hold = SalaryHold.objects.create(driver=self.drv, effective_pay_month=202612, reason="Hold", status=HoldStatus.HELD)
        run_stopped = run_monthly_payroll(202612, self.b.id, None, self.sa_user)
        li_stopped = run_stopped.lines.get(driver=self.drv)
        self.assertTrue(li_stopped.is_stopped)
        self.assertEqual(Decimal(str(li_stopped.package_snapshot["breakdown"]["deductions"]["loan"])), Decimal("0.00"))
        self.assertFalse(loan.schedule.filter(status=InstallmentStatus.DEDUCTED).exists())

        # Remove hold and re-run draft COMPUTED payroll twice -> EMI is included both times, but NOT marked DEDUCTED until LOCK
        hold.status = HoldStatus.RESUMED
        hold.save(update_fields=["status"])
        run_draft1 = run_monthly_payroll(202612, self.b.id, None, self.sa_user)
        li_d1 = run_draft1.lines.get(driver=self.drv)
        self.assertEqual(Decimal(str(li_d1.package_snapshot["breakdown"]["deductions"]["loan"])), Decimal("2569.26"))
        loan.refresh_from_db()
        self.assertEqual(loan.repaid_amount, Decimal("0.00"))
        self.assertFalse(loan.schedule.filter(status=InstallmentStatus.DEDUCTED).exists())

        # Re-run draft -> still picks up the EMI (LN-2 fix!)
        run_draft2 = run_monthly_payroll(202612, self.b.id, None, self.sa_user)
        li_d2 = run_draft2.lines.get(driver=self.drv)
        self.assertEqual(Decimal(str(li_d2.package_snapshot["breakdown"]["deductions"]["loan"])), Decimal("2569.26"))

        # Verify & Lock via checker -> NOW installment becomes DEDUCTED and loan.repaid_amount updates
        checker = User.objects.create_user(username="loan_chk@autoriders.in", email="loan_chk@autoriders.in", password="Password@123", user_type=UserType.ADMIN)
        checker.groups.add(Group.objects.get(name="super_admin"))
        AdminProfile.objects.create(user=checker)
        tok = self.client.post("/v1/admin/auth/login", {"email": "loan_chk@autoriders.in", "password": "Password@123"}, format="json").json()["access_token"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {tok}")

        from datetime import date
        from unittest.mock import patch
        with patch("apps.chauffeur_management.attendance.rulebook.ist_today", return_value=date(2027, 1, 2)):
            self.assertEqual(self.client.post(f"/v1/admin/payroll/runs/{run_draft2.id}/verify").status_code, 200)
        self.assertEqual(self.client.post(f"/v1/admin/payroll/runs/{run_draft2.id}/lock").status_code, 200)

        loan.refresh_from_db()
        self.assertEqual(loan.repaid_amount, Decimal("2569.26"))
        self.assertEqual(loan.schedule.filter(status=InstallmentStatus.DEDUCTED).count(), 1)
        self.assertEqual(loan.status, LoanStatus.ACTIVE)

    def test_pp3_lock_marks_reimbursements_paid_and_arrears_disbursed(self):
        from datetime import date
        from apps.accounts.models import AdminProfile, User, UserType
        from django.contrib.auth.models import Group
        from apps.payroll_inputs.models import (
            ArrearStatus,
            ClaimStatus,
            DriverSalaryPackage,
            ExpenseType,
            PayrollArrear,
            ReimbursementClaim,
            TaxRegimeRule,
        )
        from apps.payroll_processing.services import run_monthly_payroll

        TaxRegimeRule.objects.create(
            branch=self.b,
            branch_state="WDAY_STATE",
            pf_base="Basic",
            esic_base="Gross",
            pt_slabs=[{"min_inr": 0, "max_inr": None, "amount_inr": 0, "feb_amount_inr": None, "gender": "all"}],
            effective_from=date(2026, 1, 1),
        )
        DriverSalaryPackage.objects.create(
            driver=self.drv,
            basic=Decimal("20000.00"),
            hra=Decimal("0.00"),
            convenience=Decimal("0.00"),
            other_allowance=Decimal("0.00"),
            effective_from=date(2026, 1, 1),
        )
        claim = ReimbursementClaim.objects.create(
            claim_code="CLM-PP3-1",
            driver=self.drv,
            expense_type=ExpenseType.TOLL,
            bill_date=date(2026, 12, 5),
            claimed_amount=Decimal("500.00"),
            approved_amount=Decimal("500.00"),
            status=ClaimStatus.APPROVED,
            payout_pay_month=202612,
        )
        arrear = PayrollArrear.objects.create(
            driver=self.drv,
            arrear_for_month=202611,
            grand_total=Decimal("1500.00"),
            status=ArrearStatus.PENDING,
            payout_pay_month=202612,
        )

        run = run_monthly_payroll(202612, self.b.id, None, self.sa_user)
        li = run.lines.get(driver=self.drv)
        self.assertEqual(li.extra_allowances_total, Decimal("2000.00"))
        claim.refresh_from_db()
        arrear.refresh_from_db()
        self.assertEqual(claim.status, ClaimStatus.APPROVED)
        self.assertEqual(arrear.status, ArrearStatus.PENDING)

        checker = User.objects.create_user(username="pp3_chk@autoriders.in", email="pp3_chk@autoriders.in", password="Password@123", user_type=UserType.ADMIN)
        checker.groups.add(Group.objects.get(name="super_admin"))
        AdminProfile.objects.create(user=checker)
        tok = self.client.post("/v1/admin/auth/login", {"email": "pp3_chk@autoriders.in", "password": "Password@123"}, format="json").json()["access_token"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {tok}")

        from datetime import date
        from unittest.mock import patch
        with patch("apps.chauffeur_management.attendance.rulebook.ist_today", return_value=date(2027, 1, 2)):
            self.assertEqual(self.client.post(f"/v1/admin/payroll/runs/{run.id}/verify").status_code, 200)
        self.assertEqual(self.client.post(f"/v1/admin/payroll/runs/{run.id}/lock").status_code, 200)

        claim.refresh_from_db()
        arrear.refresh_from_db()
        self.assertEqual(claim.status, ClaimStatus.PAID)
        self.assertEqual(arrear.status, ArrearStatus.DISBURSED)

    def test_loan_skip_month_and_resume_with_payroll(self):
        from datetime import date
        from apps.payroll_inputs.models import (
            DriverLoan,
            DriverSalaryPackage,
            InstallmentStatus,
            LoanStatus,
            TaxRegimeRule,
        )
        from apps.payroll_inputs.services import generate_loan_schedule
        from apps.payroll_processing.services import run_monthly_payroll

        TaxRegimeRule.objects.create(
            branch=self.b,
            branch_state="WDAY_STATE",
            pf_base="Basic",
            esic_base="Gross",
            pt_slabs=[{"min_inr": 0, "max_inr": None, "amount_inr": 0, "feb_amount_inr": None, "gender": "all"}],
            effective_from=date(2026, 1, 1),
        )
        DriverSalaryPackage.objects.create(
            driver=self.drv,
            basic=Decimal("20000.00"),
            hra=Decimal("0.00"),
            convenience=Decimal("0.00"),
            other_allowance=Decimal("0.00"),
            effective_from=date(2026, 1, 1),
        )
        loan = DriverLoan.objects.create(
            loan_code="LN-SKIP-1",
            driver=self.drv,
            principal=Decimal("5000.00"),
            interest_rate=Decimal("0.00"),
            installments=2,
            monthly_emi=Decimal("2500.00"),
            balance_amount=Decimal("5000.00"),
            status=LoanStatus.ACTIVE,
            disbursed_at=date(2026, 11, 10),
        )
        generate_loan_schedule(loan)

        tok = self.client.post("/v1/admin/auth/login", {"email": "wday_sa@autoriders.in", "password": "Password@123"}, format="json").json()["access_token"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {tok}")

        # Skip December 2026 EMI
        r_skip = self.client.post(f"/v1/admin/payroll/loans/{loan.id}/skip-month", {"pay_month": 202612, "action": "skip"}, format="json")
        self.assertEqual(r_skip.status_code, 200)
        self.assertEqual(loan.schedule.filter(due_month=202612, status=InstallmentStatus.SKIPPED).count(), 1)
        self.assertEqual(loan.schedule.filter(status=InstallmentStatus.SCHEDULED).count(), 2)

        run_dec = run_monthly_payroll(202612, self.b.id, None, self.sa_user)
        li_dec = run_dec.lines.get(driver=self.drv)
        self.assertEqual(Decimal(str(li_dec.package_snapshot["breakdown"]["deductions"]["loan"])), Decimal("0.00"))

        # Resume December 2026 EMI -> back to 2500.00
        r_res = self.client.post(f"/v1/admin/payroll/loans/{loan.id}/skip-month", {"pay_month": 202612, "action": "resume"}, format="json")
        self.assertEqual(r_res.status_code, 200)
        run_dec2 = run_monthly_payroll(202612, self.b.id, None, self.sa_user)
        li_dec2 = run_dec2.lines.get(driver=self.drv)
        self.assertEqual(Decimal(str(li_dec2.package_snapshot["breakdown"]["deductions"]["loan"])), Decimal("2500.00"))
