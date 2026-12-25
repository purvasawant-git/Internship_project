from datetime import date
from decimal import Decimal
from django.contrib.auth.models import Group
from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import AdminProfile, Branch, User, UserType
from apps.categories.models import RideCategory
from apps.chauffeur_management.attendance.models import AttendanceMaster
from apps.drivers.models import Driver
from apps.payroll_inputs.models import DriverSalaryPackage, TaxRegimeRule
from apps.payroll_processing.models import PayrollRunStatus
from apps.payroll_processing.services import run_monthly_payroll


class CrossTabFeatureIntegrationTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.b1 = Branch.objects.create(name="Mumbai")
        self.cat = RideCategory.objects.create(name="Corporate", branch=self.b1)
        self.drv_user = User.objects.create_user(
            username="9876543210",
            mobile="9876543210",
            password="Driver@123",
            user_type=UserType.DRIVER,
        )
        self.driver = Driver.objects.create(
            user=self.drv_user,
            name="Ramesh",
            mobile="9876543210",
            branch=self.b1,
            ride_category=self.cat,
        )
        self.admin = User.objects.create_user(
            username="super@autoriders.in",
            email="super@autoriders.in",
            password="Super@123",
            user_type=UserType.ADMIN,
        )
        self.admin.groups.add(Group.objects.get(name="super_admin"))
        AdminProfile.objects.create(user=self.admin)

        res = self.client.post(
            "/v1/admin/auth/login",
            {"email": "super@autoriders.in", "password": "Super@123"},
            format="json",
        )
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.json()['access_token']}")

    def test_leave_grant_auto_syncs_attendance_and_dashboard_live_endpoints(self):
        d = date(2026, 12, 10).isoformat()
        res_grant = self.client.post(
            "/v1/admin/leaves/grant",
            {"driver_ids": [self.driver.id], "from_date": d, "to_date": d, "leave_type": "CL"},
            format="json",
        )
        self.assertEqual(res_grant.status_code, 201)

        self.assertEqual(self.client.get("/v1/admin/live/drivers").status_code, 200)
        self.assertEqual(self.client.get("/v1/admin/dashboard/analytics").status_code, 200)
        self.assertEqual(self.client.get("/v1/admin/attendance/who-is-in").status_code, 200)
        self.assertEqual(self.client.get("/v1/admin/leaves/calendar?month=2026-12").status_code, 200)
        res_emp = self.client.get("/v1/admin/leaves/employee?year=2026")
        self.assertEqual(res_emp.status_code, 200)
        row = next(x for x in res_emp.data["items"] if x["driver_id"] == self.driver.id)
        self.assertEqual(row["granted"], 1.0)
        self.assertEqual(row["availed"], 1.0)

    def test_cross_month_leave_recalculates_all_unlocked_months_and_skips_locked(self):
        TaxRegimeRule.objects.create(
            branch=self.b1,
            branch_state="Maharashtra",
            pf_base="Basic",
            esic_base="Gross",
            pt_slabs=[{"min_inr": 0, "max_inr": None, "amount_inr": 0, "feb_amount_inr": None, "gender": "all"}],
            effective_from=date(2026, 1, 1),
        )
        DriverSalaryPackage.objects.create(
            driver=self.driver,
            wage_type="daily",
            basic=Decimal("500.00"),
            hra=Decimal("0.00"),
            convenience=Decimal("0.00"),
            other_allowance=Decimal("0.00"),
            effective_from=date(2026, 1, 1),
        )
        # Driver has 1 absent day in Nov 2026 and 1 absent day in Dec 2026
        AttendanceMaster.objects.create(driver=self.driver, branch=self.b1, date=date(2026, 11, 30), status="absent")
        AttendanceMaster.objects.create(driver=self.driver, branch=self.b1, date=date(2026, 12, 1), status="absent")

        run_nov = run_monthly_payroll(202611, self.b1.id, None, self.admin)
        run_dec = run_monthly_payroll(202612, self.b1.id, None, self.admin)
        self.assertEqual(run_nov.lines.get(driver=self.driver).days_pay, Decimal("14500.00"))  # 29 * 500
        self.assertEqual(run_dec.lines.get(driver=self.driver).days_pay, Decimal("15000.00"))  # 30 * 500

        # 1. Create cross-month leave (2026-11-30 to 2026-12-01) -> BOTH Nov and Dec unlocked runs update
        res_create = self.client.post(
            "/v1/admin/leaves/calendar",
            {
                "driver_id": self.driver.id,
                "from_date": "2026-11-30",
                "to_date": "2026-12-01",
                "leave_type": "CL",
            },
            format="json",
        )
        self.assertEqual(res_create.status_code, 201)
        leave_id = res_create.data["id"]
        self.assertEqual(run_nov.lines.get(driver=self.driver).days_pay, Decimal("15000.00"))  # 30 * 500
        self.assertEqual(run_dec.lines.get(driver=self.driver).days_pay, Decimal("15500.00"))  # 31 * 500

        # 2. Edit leave to Dec-only (2026-12-01 to 2026-12-01) -> old month Nov must revert to 29 * 500
        res_patch = self.client.patch(
            f"/v1/admin/leaves/calendar/{leave_id}",
            {"from_date": "2026-12-01", "to_date": "2026-12-01"},
            format="json",
        )
        self.assertEqual(res_patch.status_code, 200)
        self.assertEqual(run_nov.lines.get(driver=self.driver).days_pay, Decimal("14500.00"))
        self.assertEqual(run_dec.lines.get(driver=self.driver).days_pay, Decimal("15500.00"))

        # 3. Lock Dec run, then delete leave -> locked Dec run must NOT change
        run_dec.status = PayrollRunStatus.LOCKED
        run_dec.save(update_fields=["status"])
        res_del = self.client.delete(f"/v1/admin/leaves/calendar/{leave_id}")
        self.assertEqual(res_del.status_code, 200)
        self.assertEqual(run_dec.lines.get(driver=self.driver).days_pay, Decimal("15500.00"))
