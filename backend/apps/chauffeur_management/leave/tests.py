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
            basic=Decimal("15000.00"),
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
        self.assertEqual(run_nov.lines.get(driver=self.driver).days_pay, Decimal("14500.00"))  # 15000 * 29/30
        self.assertEqual(run_dec.lines.get(driver=self.driver).days_pay, Decimal("14516.13"))  # 15000 * 30/31

        from unittest.mock import patch
        with patch("apps.chauffeur_management.leave.views.ist_today", return_value=date(2026, 11, 20)):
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
            self.assertEqual(run_nov.lines.get(driver=self.driver).days_pay, Decimal("15000.00"))
            self.assertEqual(run_dec.lines.get(driver=self.driver).days_pay, Decimal("15000.00"))

            # 2. Edit leave to Dec-only (2026-12-01 to 2026-12-01) -> old month Nov must revert to 14500.00
            res_patch = self.client.patch(
                f"/v1/admin/leaves/calendar/{leave_id}",
                {"from_date": "2026-12-01", "to_date": "2026-12-01"},
                format="json",
            )
            self.assertEqual(res_patch.status_code, 200)
            self.assertEqual(run_nov.lines.get(driver=self.driver).days_pay, Decimal("14500.00"))
            self.assertEqual(run_dec.lines.get(driver=self.driver).days_pay, Decimal("15000.00"))

            # 3. Lock Dec run, then delete leave -> locked Dec run must NOT change
            run_dec.status = PayrollRunStatus.LOCKED
            run_dec.save(update_fields=["status"])
            res_del = self.client.delete(f"/v1/admin/leaves/calendar/{leave_id}")
            self.assertEqual(res_del.status_code, 200)
            self.assertEqual(run_dec.lines.get(driver=self.driver).days_pay, Decimal("15000.00"))

    def test_holiday_dissolves_leave_prev_month_guards_and_app_approver_name(self):
        from unittest.mock import patch
        from apps.accounts.models import AdminProfile, User, UserType
        from apps.chauffeur_management.leave.models import DriverLeave
        from apps.payroll_processing.models import PayrollRun, PayrollRunStatus

        # Ensure admin has a display name in AdminProfile
        AdminProfile.objects.update_or_create(user=self.admin, defaults={"name": "Poorva Admin"})

        with patch("apps.chauffeur_management.leave.views.ist_today", return_value=date(2026, 12, 29)), \
             patch("apps.chauffeur_management.admin_tools.holiday_views.ist_today", return_value=date(2026, 12, 29)):
            # 1. Admin cannot manually apply leave in previous month (2026-11-15)
            r_prev = self.client.post(
                "/v1/admin/leaves/calendar",
                {"driver_id": self.driver.id, "from_date": "2026-11-15", "to_date": "2026-11-15", "leave_type": "CL"},
                format="json",
            )
            self.assertEqual(r_prev.status_code, 409)

            # 2. Admin applies leave on 2026-12-23..2026-12-25, then Christmas holiday on 2026-12-24 dissolves 24th
            r_lv = self.client.post(
                "/v1/admin/leaves/calendar",
                {"driver_id": self.driver.id, "from_date": "2026-12-23", "to_date": "2026-12-25", "leave_type": "CL"},
                format="json",
            )
            self.assertEqual(r_lv.status_code, 201)

            r_hol = self.client.post(
                "/v1/admin/attendance-config/holidays",
                {"date": "2026-12-24", "name": "Christmas", "branch_id": self.b1.id, "is_national": False},
                format="json",
            )
            self.assertEqual(r_hol.status_code, 201)
            leaves_left = list(DriverLeave.objects.filter(driver=self.driver).order_by("from_date"))
            self.assertEqual(len(leaves_left), 2)
            self.assertEqual((leaves_left[0].from_date, leaves_left[0].to_date), (date(2026, 12, 23), date(2026, 12, 23)))
            self.assertEqual((leaves_left[1].from_date, leaves_left[1].to_date), (date(2026, 12, 25), date(2026, 12, 25)))

            # 3. Admin cannot apply leave on declared holiday 2026-12-24
            r_on_hol = self.client.post(
                "/v1/admin/leaves/calendar",
                {"driver_id": self.driver.id, "from_date": "2026-12-24", "to_date": "2026-12-24", "leave_type": "SL"},
                format="json",
            )
            self.assertEqual(r_on_hol.status_code, 409)

            # 4. Holiday allowed for 1 previous month (Nov 2026) when NOT verified, blocked for Oct 2026, blocked once Nov is VERIFIED
            r_oct = self.client.post(
                "/v1/admin/attendance-config/holidays",
                {"date": "2026-10-15", "name": "Too Old", "branch_id": self.b1.id, "is_national": False},
                format="json",
            )
            self.assertEqual(r_oct.status_code, 409)

            r_nov_ok = self.client.post(
                "/v1/admin/attendance-config/holidays",
                {"date": "2026-11-15", "name": "Nov Holiday", "branch_id": self.b1.id, "is_national": False},
                format="json",
            )
            self.assertEqual(r_nov_ok.status_code, 201)

            PayrollRun.objects.create(pay_month=202611, branch=self.b1, status=PayrollRunStatus.VERIFIED, created_by=self.admin)
            r_nov_blocked = self.client.post(
                "/v1/admin/attendance-config/holidays",
                {"date": "2026-11-16", "name": "Nov After Verify", "branch_id": self.b1.id, "is_national": False},
                format="json",
            )
            self.assertEqual(r_nov_blocked.status_code, 409)

        # 5. Driver app leave serializer returns Admin's name (not email) for approved_by_name
        from apps.chauffeur_management.leave.driver_views import _serialize_driver_leave
        serialized = _serialize_driver_leave(leaves_left[0])
        self.assertEqual(serialized["approved_by_name"], "Poorva Admin")
