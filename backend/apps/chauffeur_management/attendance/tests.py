from datetime import date, datetime, timezone as dt_timezone
from decimal import Decimal
from django.contrib.auth.models import Group
from django.db import IntegrityError, transaction
from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import (
    AdminBranchScope,
    AdminCategoryScope,
    AdminProfile,
    Branch,
    User,
    UserType,
)
from apps.audit.models import AuditLog
from apps.categories.models import RideCategory
from apps.chauffeur_management.attendance.models import AttendanceMaster, HolidayList
from apps.chauffeur_management.attendance.rulebook import FLAG_MISSING_PUNCH_OUT, IST, evaluate_driver_day_attendance
from apps.drivers.models import Driver
from apps.payroll_inputs.models import DriverSalaryPackage, TaxRegimeRule
from apps.payroll_processing.models import PayrollRunStatus
from apps.payroll_processing.services import run_monthly_payroll
from apps.shifts.models import ShiftPunch, ShiftStatus
from apps.shifts.services import auto_close_shift_if_stale


class HolidayConstraintPostgresTests(TestCase):
    def setUp(self):
        self.b1 = Branch.objects.create(name="Mumbai", state="Maharashtra")

    def test_nulls_distinct_false_blocks_duplicate_national_and_branch_holidays(self):
        HolidayList.objects.create(date=date(2026, 1, 26), name="Republic Day", is_national=True)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                HolidayList.objects.create(date=date(2026, 1, 26), name="Duplicate Republic Day", is_national=True)

        HolidayList.objects.create(date=date(2026, 5, 1), name="Maharashtra Day", branch=self.b1, is_national=False)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                HolidayList.objects.create(date=date(2026, 5, 1), name="Dup MH Day", branch=self.b1, is_national=False)

    def test_is_national_requires_null_branch_and_category(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                HolidayList.objects.create(date=date(2026, 8, 15), name="Bad National", branch=self.b1, is_national=True)


class AttendanceFlagResolutionAndOvertimeTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.b1 = Branch.objects.create(name="OT1_B1", state="Maharashtra")
        self.b2 = Branch.objects.create(name="OT1_B2", state="Delhi")
        self.cat1 = RideCategory.objects.create(name="OT1_CAT1", type="Corporate", branch=self.b1, duty_hours=Decimal("9.0"))
        self.cat2 = RideCategory.objects.create(name="OT1_CAT2", type="Corporate", branch=self.b1, duty_hours=Decimal("9.0"))

        TaxRegimeRule.objects.create(
            branch=self.b1,
            branch_state="OT1_B1 (Maharashtra)",
            pf_rate=Decimal("12.00"),
            esic_rate=Decimal("0.75"),
            esic_wage_ceiling=Decimal("21000.00"),
            effective_from=date(2026, 1, 1),
        )

        self.super_admin = User.objects.create_user(
            username="ot1_sa@autoriders.in", email="ot1_sa@autoriders.in", password="Password@123", user_type=UserType.ADMIN
        )
        self.super_admin.groups.add(Group.objects.get(name="super_admin"))
        AdminProfile.objects.create(user=self.super_admin, name="SA", branch=self.b1)

        self.ba_cat1 = User.objects.create_user(
            username="ot1_ba@autoriders.in", email="ot1_ba@autoriders.in", password="Password@123", user_type=UserType.ADMIN
        )
        self.ba_cat1.groups.add(Group.objects.get(name="branch_admin"))
        ba_prof = AdminProfile.objects.create(user=self.ba_cat1, name="BA", branch=self.b1)
        AdminBranchScope.objects.create(admin_profile=ba_prof, branch=self.b1)
        AdminCategoryScope.objects.create(admin_profile=ba_prof, ride_category=self.cat1)

        self.viewer = User.objects.create_user(
            username="ot1_vw@autoriders.in", email="ot1_vw@autoriders.in", password="Password@123", user_type=UserType.ADMIN
        )
        self.viewer.groups.add(Group.objects.get(name="viewer"))
        vw_prof = AdminProfile.objects.create(user=self.viewer, name="VW", branch=self.b1)
        AdminBranchScope.objects.create(admin_profile=vw_prof, branch=self.b1)

        self.operator = User.objects.create_user(
            username="ot1_op@autoriders.in", email="ot1_op@autoriders.in", password="Password@123", user_type=UserType.ADMIN
        )
        self.operator.groups.add(Group.objects.get(name="operator"))
        op_prof = AdminProfile.objects.create(user=self.operator, name="OP", branch=self.b1)
        AdminBranchScope.objects.create(admin_profile=op_prof, branch=self.b1)
        AdminCategoryScope.objects.create(admin_profile=op_prof, ride_category=self.cat1)

        self.payroll_mgr = User.objects.create_user(
            username="ot1_pm@autoriders.in", email="ot1_pm@autoriders.in", password="Password@123", user_type=UserType.ADMIN
        )
        self.payroll_mgr.groups.add(Group.objects.get(name="payroll_manager"))
        pm_prof = AdminProfile.objects.create(user=self.payroll_mgr, name="PM", branch=self.b1)
        AdminBranchScope.objects.create(admin_profile=pm_prof, branch=self.b1)

        u1 = User.objects.create_user(username="9300000001", mobile="9300000001", password="Password@123", user_type=UserType.DRIVER)
        self.d1 = Driver.objects.create(user=u1, name="OT1 DRIVER ONE", mobile="9300000001", branch=self.b1, ride_category=self.cat1)
        DriverSalaryPackage.objects.create(
            driver=self.d1, basic=Decimal("15000"), hra=Decimal("0"), convenience=Decimal("0"),
            other_allowance=Decimal("0"), overtime_rate=Decimal("200"), effective_from=date(2026, 1, 1),
        )

        u2 = User.objects.create_user(username="9300000002", mobile="9300000002", password="Password@123", user_type=UserType.DRIVER)
        self.d2 = Driver.objects.create(user=u2, name="OT1 DRIVER CAT2", mobile="9300000002", branch=self.b1, ride_category=self.cat2)

        # Day 1: clean overtime (11h = 9h + 2h OT)
        ShiftPunch.objects.create(
            driver=self.d1, business_date=date(2026, 6, 1), shift_no=1,
            punch_in_at=datetime(2026, 6, 1, 3, 30, tzinfo=dt_timezone.utc),
            punch_out_at=datetime(2026, 6, 1, 14, 30, tzinfo=dt_timezone.utc),
            status=ShiftStatus.CLOSED,
        )
        evaluate_driver_day_attendance(self.d1, date(2026, 6, 1))

        # Day 2: mocked GPS with 12h (3h OT) -> review & pending
        self.flagged_shift = ShiftPunch.objects.create(
            driver=self.d1, business_date=date(2026, 6, 2), shift_no=1,
            punch_in_at=datetime(2026, 6, 2, 3, 30, tzinfo=dt_timezone.utc),
            punch_out_at=datetime(2026, 6, 2, 15, 30, tzinfo=dt_timezone.utc),
            in_is_mocked=True, in_flagged=True, status=ShiftStatus.CLOSED,
        )
        evaluate_driver_day_attendance(self.d1, date(2026, 6, 2))

    def _login(self, email: str):
        tok = self.client.post("/v1/admin/auth/login", {"email": email, "password": "Password@123"}, format="json").json()["access_token"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {tok}")

    def test_review_day_unpaid_scope_approve_reject_reeval_punch_change_and_post_lock(self):
        # 1. Unresolved review day adds 0 paid day & 0 OT in payroll and Overtime page (30 - 1 review = 29)
        run = run_monthly_payroll(202606, self.b1.id, None, self.super_admin)
        li = run.lines.get(driver=self.d1)
        self.assertEqual(li.attendance_snapshot["paid_days"], 29.0)
        self.assertEqual(li.attendance_snapshot["ot_hours"], 2.0)
        self.assertEqual(li.total_ot, Decimal("400.00"))
        self.assertEqual(li.attendance_snapshot["pending_flagged_count"], 1)
        self.assertEqual(li.attendance_snapshot["pending_flagged_dates"], ["2026-06-02"])
        self.assertEqual(li.attendance_snapshot["pending_held_ot_hours"], 3.0)

        self._login("ot1_sa@autoriders.in")
        ot_res = self.client.get("/v1/admin/attendance/overtime?month=2026-06")
        self.assertEqual(ot_res.status_code, 200)
        self.assertEqual([x["date"] for x in ot_res.data["items"]], ["2026-06-01"])

        # 2. Viewer and payroll_manager refused (403); operator allowed to approve/reject flagged days in scope, but refused general edit_attendance
        self._login("ot1_vw@autoriders.in")
        self.assertEqual(
            self.client.post("/v1/admin/attendance/resolve-flag", {"driver_id": self.d1.id, "date": "2026-06-02", "action": "approve", "reason": "ok"}, format="json").status_code,
            403,
        )
        self._login("ot1_pm@autoriders.in")
        self.assertEqual(
            self.client.post("/v1/admin/attendance/resolve-flag", {"driver_id": self.d1.id, "date": "2026-06-02", "action": "approve", "reason": "ok"}, format="json").status_code,
            403,
        )
        self._login("ot1_op@autoriders.in")
        self.assertEqual(
            self.client.put("/v1/admin/attendance/day", {"driver_id": self.d1.id, "date": "2026-06-02", "status": "present"}, format="json").status_code,
            403,
        )
        self.assertEqual(
            self.client.put("/v1/admin/attendance/day", {"driver_id": self.d1.id, "date": "2026-06-02", "waive_flags": True, "reason": "bypass"}, format="json").status_code,
            403,
        )
        self.assertEqual(
            self.client.post("/v1/admin/attendance/resolve-flag", {"driver_id": self.d2.id, "date": "2026-06-02", "action": "approve", "reason": "ok"}, format="json").status_code,
            404,
        )
        op_rej = self.client.post(
            "/v1/admin/attendance/resolve-flag",
            {"driver_id": self.d1.id, "date": "2026-06-02", "action": "reject", "reason": "Operator verified invalid GPS"},
            format="json",
        )
        self.assertEqual(op_rej.status_code, 200)
        self._login("ot1_ba@autoriders.in")
        self.assertEqual(
            self.client.post("/v1/admin/attendance/resolve-flag", {"driver_id": self.d2.id, "date": "2026-06-02", "action": "approve", "reason": "ok"}, format="json").status_code,
            404,
        )
        self.assertEqual(
            self.client.post("/v1/admin/attendance/resolve-flag", {"driver_id": self.d1.id, "date": "2026-06-02", "action": "approve", "reason": "   "}, format="json").status_code,
            400,
        )

        # 3. Reject -> stays unpaid with 0 OT; audit logged
        rej = self.client.post(
            "/v1/admin/attendance/resolve-flag",
            {"driver_id": self.d1.id, "date": "2026-06-02", "action": "reject", "reason": "Fake GPS confirmed"},
            format="json",
        )
        self.assertEqual(rej.status_code, 200)
        self.assertEqual(rej.data["flag_resolution"], "rejected")
        self.assertTrue(AuditLog.objects.filter(action="flag_rejected", target_id=rej.data["id"]).exists())

        run = run_monthly_payroll(202606, self.b1.id, None, self.super_admin)
        li = run.lines.get(driver=self.d1)
        self.assertEqual(li.attendance_snapshot["paid_days"], 29.0)
        self.assertEqual(li.attendance_snapshot["ot_hours"], 2.0)

        # 4. Re-evaluation must NOT overwrite decision; punch change sends day back to review
        evaluate_driver_day_attendance(self.d1, date(2026, 6, 2), force_reevaluate=True)
        m2 = AttendanceMaster.objects.get(driver=self.d1, date=date(2026, 6, 2))
        self.assertEqual(m2.flag_resolution, "rejected")

        self._login("ot1_sa@autoriders.in")
        patch_res = self.client.patch(
            f"/v1/admin/shifts/{self.flagged_shift.id}",
            {"punch_out_at": "2026-06-02T15:35:00+00:00", "reason": "Driver corrected punch"},
            format="json",
        )
        self.assertEqual(patch_res.status_code, 200)
        m2.refresh_from_db()
        self.assertEqual(m2.status, "review")
        self.assertEqual(m2.flag_resolution, "pending")
        self.assertFalse(m2.locked_by_override)

        # 5. Lock run with pending day, then approve after lock -> locked run unchanged & listed in post_lock_approvals
        run.status = PayrollRunStatus.VERIFIED
        run.save(update_fields=["status"])
        self._login("ot1_ba@autoriders.in")
        # super_admin created the run, ba_cat1 locks it (maker-checker)
        lock_res = self.client.post(f"/v1/admin/payroll/runs/{run.id}/lock")
        self.assertEqual(lock_res.status_code, 200)

        app_res = self.client.post(
            "/v1/admin/attendance/resolve-flag",
            {"driver_id": self.d1.id, "date": "2026-06-02", "action": "approve", "reason": "Verified trip sheet"},
            format="json",
        )
        self.assertEqual(app_res.status_code, 200)
        self.assertTrue(app_res.data["post_lock_arrear_needed"])
        self.assertTrue(AuditLog.objects.filter(action="flag_approved", target_id=app_res.data["id"]).exists())

        # Locked run line still has 29 paid days & 2h OT, and post_lock_approvals lists 2026-06-02
        self._login("ot1_sa@autoriders.in")
        detail = self.client.get(f"/v1/admin/payroll/runs/{run.id}")
        self.assertEqual(detail.status_code, 200)
        locked_line = next(x for x in detail.data["lines"] if x["driver_id"] == self.d1.id)
        self.assertEqual(locked_line["attendance_snapshot"]["paid_days"], 29.0)
        self.assertEqual(locked_line["total_ot"], 400.0)
        self.assertEqual(len(detail.data["post_lock_approvals"]), 1)
        self.assertEqual(detail.data["post_lock_approvals"][0]["date"], "2026-06-02")
        self.assertEqual(detail.data["post_lock_approvals"][0]["overtime_hours"], 3.08)

        # Overtime page now includes 2026-06-02
        ot_after = self.client.get("/v1/admin/attendance/overtime?month=2026-06")
        self.assertEqual(sorted([x["date"] for x in ot_after.data["items"]]), ["2026-06-01", "2026-06-02"])

    def test_auto_closed_early_punch_in_review_zero_ot_approve_and_manual_correction(self):
        # 09:00-18:00 schedule, punch-in early at 07:00 IST on 2026-06-03 with no punch-out
        self.cat1.reporting_from = "09:00"
        self.cat1.reporting_to = "18:00"
        self.cat1.duty_hours = Decimal("9.00")
        self.cat1.save()

        shift = ShiftPunch.objects.create(
            driver=self.d1,
            business_date=date(2026, 6, 3),
            shift_no=1,
            punch_in_at=datetime(2026, 6, 3, 7, 0, tzinfo=IST).astimezone(dt_timezone.utc),
            status=ShiftStatus.OPEN,
        )
        # Run auto-close well after 18:00 + grace
        closed = auto_close_shift_if_stale(shift, now_utc=datetime(2026, 6, 4, 5, 0, tzinfo=dt_timezone.utc))
        self.assertTrue(closed)
        shift.refresh_from_db()
        self.assertEqual(shift.status, ShiftStatus.AUTO_CLOSED)
        self.assertEqual(shift.punch_out_at.astimezone(IST), datetime(2026, 6, 3, 18, 0, tzinfo=IST))

        master = AttendanceMaster.objects.get(driver=self.d1, date=date(2026, 6, 3))
        self.assertEqual(master.status, "review")
        self.assertEqual(master.flag_resolution, "pending")
        self.assertTrue(master.flag_mask & FLAG_MISSING_PUNCH_OUT)
        self.assertEqual(master.overtime_hours, Decimal("0.00"))

        # Approving it pays the day with 0 OT even though driver punched in early at 07:00
        self._login("ot1_ba@autoriders.in")
        app = self.client.post(
            "/v1/admin/attendance/resolve-flag",
            {"driver_id": self.d1.id, "date": "2026-06-03", "action": "approve", "reason": "Driver forgot punch out"},
            format="json",
        )
        self.assertEqual(app.status_code, 200)
        self.assertEqual(app.data["status"], "present")
        self.assertEqual(app.data["overtime_hours"], 0.0)

        # Later manual punch-out correction (19:00 IST) sends day back to review and recalculates OT (07:00-19:00 = 12h -> 3h OT)
        self._login("ot1_sa@autoriders.in")
        corr = self.client.patch(
            f"/v1/admin/shifts/{shift.id}",
            {"punch_out_at": "2026-06-03T19:00:00+05:30", "reason": "Verified gate register out time"},
            format="json",
        )
        self.assertEqual(corr.status_code, 200)
        master.refresh_from_db()
        self.assertEqual(master.status, "review")
        self.assertEqual(master.flag_resolution, "pending")
        self.assertFalse(master.locked_by_override)
        self.assertEqual(master.overtime_hours, Decimal("3.00"))

    def test_auto_close_overnight_schedule(self):
        night_cat = RideCategory.objects.create(
            name="OT2_NIGHT",
            type="STR",
            branch=self.b1,
            reporting_from="22:00",
            reporting_to="07:30",
            duty_hours=Decimal("9.50"),
        )
        u3 = User.objects.create_user(username="9300000003", mobile="9300000003", password="Password@123", user_type=UserType.DRIVER)
        d3 = Driver.objects.create(user=u3, name="OT2 NIGHT DRIVER", mobile="9300000003", branch=self.b1, ride_category=night_cat)

        shift = ShiftPunch.objects.create(
            driver=d3,
            business_date=date(2026, 6, 5),
            shift_no=1,
            punch_in_at=datetime(2026, 6, 5, 22, 0, tzinfo=IST).astimezone(dt_timezone.utc),
            status=ShiftStatus.OPEN,
        )
        closed = auto_close_shift_if_stale(shift, now_utc=datetime(2026, 6, 6, 15, 0, tzinfo=IST).astimezone(dt_timezone.utc))
        self.assertTrue(closed)
        shift.refresh_from_db()
        self.assertEqual(shift.status, ShiftStatus.AUTO_CLOSED)
        self.assertEqual(shift.punch_out_at.astimezone(IST), datetime(2026, 6, 6, 7, 30, tzinfo=IST))

        master = AttendanceMaster.objects.get(driver=d3, date=date(2026, 6, 5))
        self.assertEqual(master.status, "review")
        self.assertTrue(master.flag_mask & FLAG_MISSING_PUNCH_OUT)
        self.assertEqual(master.overtime_hours, Decimal("0.00"))

    def test_ot5_manual_absent_or_unworked_holiday_zeros_hours_and_audit(self):
        # Day 1 (2026-06-01) has 2.00h OT and 11.00h duty_hours_worked
        m1 = AttendanceMaster.objects.get(driver=self.d1, date=date(2026, 6, 1))
        self.assertEqual(m1.overtime_hours, Decimal("2.00"))
        self.assertEqual(m1.duty_hours_worked, Decimal("11.00"))

        self._login("ot1_sa@autoriders.in")
        # Manual edit to "present" keeps calculated hours
        pres = self.client.put(
            "/v1/admin/attendance/day",
            {"driver_id": self.d1.id, "date": "2026-06-01", "status": "present", "note": "Keep hours"},
            format="json",
        )
        self.assertEqual(pres.status_code, 200)
        self.assertEqual(pres.data["overtime_hours"], 2.0)
        self.assertEqual(pres.data["duty_hours_worked"], 11.0)

        # Manual edit to "absent" zeros OT, duty hours, worked_on_offday, allowance and logs old values
        abs_res = self.client.put(
            "/v1/admin/attendance/day",
            {"driver_id": self.d1.id, "date": "2026-06-01", "status": "absent", "note": "Did not report"},
            format="json",
        )
        self.assertEqual(abs_res.status_code, 200)
        self.assertEqual(abs_res.data["status"], "absent")
        self.assertEqual(abs_res.data["overtime_hours"], 0.0)
        self.assertEqual(abs_res.data["duty_hours_worked"], 0.0)

        log = AuditLog.objects.filter(action="attendance_override", target_id=m1.id).latest("created_at")
        self.assertEqual(log.details["old_values"]["overtime_hours"], 2.0)
        self.assertEqual(log.details["old_values"]["duty_hours_worked"], 11.0)

        # Both Attendance Overview and Overtime page reflect the zeroed day
        ot_res = self.client.get("/v1/admin/attendance/overtime?month=2026-06")
        self.assertEqual(ot_res.status_code, 200)
        self.assertFalse(any(x["date"] == "2026-06-01" for x in ot_res.data["items"]))

        ov_res = self.client.get("/v1/admin/attendance?month=2026-06")
        self.assertEqual(ov_res.status_code, 200)
        d1_row = next(x for x in ov_res.data["items"] if x["id"] == self.d1.id)
        self.assertEqual(d1_row["days"]["2026-06-01"]["status"], "absent")
        self.assertGreaterEqual(d1_row["summary"]["absent_count"], 1)

        # Re-evaluating must NOT bring hours back unless punches change
        evaluate_driver_day_attendance(self.d1, date(2026, 6, 1), force_reevaluate=True)
        m1.refresh_from_db()
        self.assertEqual(m1.status, "absent")
        self.assertEqual(m1.overtime_hours, Decimal("0.00"))
        self.assertEqual(m1.duty_hours_worked, Decimal("0.00"))

        # Bulk update to "holiday" on a day with no worked shift zeros hours
        m_unworked = AttendanceMaster.objects.create(
            driver=self.d1,
            branch=self.b1,
            date=date(2026, 6, 10),
            status="overtime",
            worked_on_offday=True,
            duty_hours_worked=Decimal("10.00"),
            overtime_hours=Decimal("1.00"),
            allowance_amount=Decimal("200.00"),
        )
        bulk = self.client.put(
            "/v1/admin/attendance/days",
            {"updates": [{"driver_id": self.d1.id, "date": "2026-06-10", "status": "holiday"}]},
            format="json",
        )
        self.assertEqual(bulk.status_code, 200)
        m_unworked.refresh_from_db()
        self.assertEqual(m_unworked.overtime_hours, Decimal("0.00"))
        self.assertEqual(m_unworked.duty_hours_worked, Decimal("0.00"))
        self.assertFalse(m_unworked.worked_on_offday)
        self.assertEqual(m_unworked.allowance_amount, Decimal("0.00"))

    def test_custom_reporting_times_compute_duty_hours_including_overnight(self):
        # Category has 9.0h duty; custom 10:00-20:00 (10h) -> 10h worked = 0 OT (present)
        self.d1.custom_reporting_from = "10:00"
        self.d1.custom_reporting_to = "20:00"
        self.d1.save(update_fields=["custom_reporting_from", "custom_reporting_to"])

        ShiftPunch.objects.create(
            driver=self.d1,
            business_date=date(2026, 6, 11),
            shift_no=1,
            punch_in_at=datetime(2026, 6, 11, 4, 30, tzinfo=dt_timezone.utc),   # 10:00 IST
            punch_out_at=datetime(2026, 6, 11, 14, 30, tzinfo=dt_timezone.utc), # 20:00 IST (10h)
            status=ShiftStatus.CLOSED,
        )
        m_day = evaluate_driver_day_attendance(self.d1, date(2026, 6, 11))
        self.assertEqual(m_day.status, "present")
        self.assertEqual(m_day.duty_hours_worked, Decimal("10.00"))
        self.assertEqual(m_day.overtime_hours, Decimal("0.00"))

        # Overnight custom 22:00-07:30 (9.5h) -> 11h worked = 1.50h OT (overtime)
        self.d1.custom_reporting_from = "22:00"
        self.d1.custom_reporting_to = "07:30"
        self.d1.save(update_fields=["custom_reporting_from", "custom_reporting_to"])

        ShiftPunch.objects.create(
            driver=self.d1,
            business_date=date(2026, 6, 12),
            shift_no=1,
            punch_in_at=datetime(2026, 6, 12, 16, 30, tzinfo=dt_timezone.utc), # 22:00 IST
            punch_out_at=datetime(2026, 6, 13, 3, 30, tzinfo=dt_timezone.utc), # 09:00 IST (+11h)
            status=ShiftStatus.CLOSED,
        )
        m_night = evaluate_driver_day_attendance(self.d1, date(2026, 6, 12))
        self.assertEqual(m_night.status, "overtime")
        self.assertEqual(m_night.duty_hours_worked, Decimal("11.00"))
        self.assertEqual(m_night.overtime_hours, Decimal("1.50"))
