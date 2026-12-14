from decimal import Decimal
from django.contrib.auth.models import Group
from django.db import DatabaseError, connection, transaction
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
