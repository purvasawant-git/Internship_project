from datetime import date, datetime
from zoneinfo import ZoneInfo
from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import AdminRole, AdminUser, Branch
from apps.accounts.security import hash_password
from apps.attendance.models import AttendanceFlagResolution, AttendanceMaster
from apps.attendance.rulebook import evaluate_driver_day_attendance, inspect_driver_day_constraints
from apps.audit.models import AuditLog
from apps.categories.models import RideCategory
from apps.drivers.models import Driver
from apps.shifts.models import ShiftPunch, ShiftStatus

IST = ZoneInfo("Asia/Kolkata")


class AttendanceIsolationAndReadOnlyTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.b1 = Branch.objects.create(name="Mumbai")
        self.b2 = Branch.objects.create(name="Pune")
        self.cat = RideCategory.objects.create(
            name="Corp 9h",
            branch=self.b1,
            reporting_from="09:00",
            reporting_to="18:00",
            working_hours_display="9 h 0 m",
        )
        self.driver = Driver.objects.create(
            name="Ramesh",
            mobile="9876543210",
            password_hash=hash_password("Driver@123"),
            branch=self.b1,
            category=self.cat,
            must_change_password=False,
        )
        self.branch_admin = AdminUser.objects.create(
            name="MumbaiAdmin",
            email="m@autoriders.in",
            password_hash=hash_password("Admin@123"),
            role=AdminRole.BRANCH_ADMIN,
            branch=self.b1,
            permissions={"can_view_attendance": True, "can_edit_attendance": True, "can_export": True},
        )
        res = self.client.post("/v1/admin/auth/login", {"email": "m@autoriders.in", "password": "Admin@123"}, format="json")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.json()['access_token']}")

    def test_get_attendance_is_strictly_read_only_and_export_blocks_cross_branch(self):
        today = timezone.localdate()
        res = self.client.get(f"/v1/admin/attendance?month={today.strftime('%Y-%m')}")
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertIn("summary", body["items"][0])
        self.assertEqual(body["items"][0]["summary"]["days_worked"], 0)
        self.assertEqual(body["items"][0]["id"], self.driver.id)
        self.assertEqual(AttendanceMaster.objects.count(), 0)

        res_insp = self.client.get(f"/v1/admin/attendance/inspect?driver_id={self.driver.id}&date={today.isoformat()}")
        self.assertEqual(res_insp.status_code, 200)
        self.assertEqual(AttendanceMaster.objects.count(), 0)

        res_exp = self.client.get(f"/v1/admin/attendance/export?month={today.strftime('%Y-%m')}&branch_id={self.b2.id}")
        self.assertEqual(res_exp.status_code, 403)

    def test_nine_rule_engine_constraints_and_present_evaluation(self):
        # Clean on-time shift (Monday 2026-12-07, 09:00 -> 18:05 IST) => present
        d_ok = date(2026, 12, 7)
        ShiftPunch.objects.create(
            driver=self.driver,
            business_date=d_ok,
            shift_no=1,
            punch_in_at=datetime(2026, 12, 7, 9, 0, tzinfo=IST),
            punch_out_at=datetime(2026, 12, 7, 18, 5, tzinfo=IST),
            in_accuracy_m=15.0,
            out_accuracy_m=12.0,
            status=ShiftStatus.CLOSED,
            category="Corp 9h",
        )
        day_ok = evaluate_driver_day_attendance(self.driver, d_ok)
        self.assertEqual(day_ok.status, "present")

        # Violating shift (Tuesday 2026-12-08: 45m late, 30m early out, mock GPS, category mismatch)
        d_bad = date(2026, 12, 8)
        ShiftPunch.objects.create(
            driver=self.driver,
            business_date=d_bad,
            shift_no=1,
            punch_in_at=datetime(2026, 12, 8, 9, 45, tzinfo=IST),
            punch_out_at=datetime(2026, 12, 8, 17, 30, tzinfo=IST),
            in_is_mocked=True,
            status=ShiftStatus.CLOSED,
            category="Other Cat",
        )
        insp = inspect_driver_day_constraints(self.driver, d_bad)
        fail_codes = {f["code"] for f in insp["failures"]}
        warn_codes = {w["code"] for w in insp["warnings"]}
        self.assertIn("LATE_PUNCH_IN", fail_codes)
        self.assertIn("EARLY_PUNCH_OUT", fail_codes)
        self.assertIn("SHORTFALL_HOURS", fail_codes)
        self.assertIn("MOCK_GPS", fail_codes)
        self.assertIn("CATEGORY_MISMATCH", warn_codes)
        self.assertTrue(insp["requires_escalation"])
        self.assertFalse(insp["can_mark_present"])


class AttendanceWaiverAndBulkUpdateTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.branch = Branch.objects.create(name="Mumbai")
        self.cat = RideCategory.objects.create(
            name="Corp 9h",
            branch=self.branch,
            reporting_from="09:00",
            reporting_to="18:00",
            working_hours_display="9 h 0 m",
        )
        self.driver = Driver.objects.create(
            name="Ramesh",
            mobile="9876543210",
            password_hash=hash_password("Driver@123"),
            branch=self.branch,
            category=self.cat,
            must_change_password=False,
        )
        self.admin = AdminUser.objects.create(
            name="MumbaiAdmin",
            email="m@autoriders.in",
            password_hash=hash_password("Admin@123"),
            role=AdminRole.BRANCH_ADMIN,
            branch=self.branch,
            permissions={"can_view_attendance": True, "can_edit_attendance": True},
        )
        res = self.client.post("/v1/admin/auth/login", {"email": "m@autoriders.in", "password": "Admin@123"}, format="json")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.json()['access_token']}")

        # Tuesday 2026-12-08: LATE_PUNCH_IN + MOCK_GPS (2 hard failures) + CATEGORY_MISMATCH (warning)
        self.bad_date = date(2026, 12, 8)
        ShiftPunch.objects.create(
            driver=self.driver,
            business_date=self.bad_date,
            shift_no=1,
            punch_in_at=datetime(2026, 12, 8, 9, 45, tzinfo=IST),
            punch_out_at=datetime(2026, 12, 8, 18, 45, tzinfo=IST),
            in_is_mocked=True,
            status=ShiftStatus.CLOSED,
            category="Other Cat",
        )
        self.prev_day = AttendanceMaster.objects.create(
            driver=self.driver,
            date=self.bad_date,
            status="review",
        )

    def test_day_update_waivers_validation_and_resolution(self):
        # 1. Partial waivers without top-level reason -> 400
        res_partial = self.client.put(
            "/v1/admin/attendance/day",
            {
                "driver_id": self.driver.id,
                "date": self.bad_date.isoformat(),
                "status": "present",
                "waivers": {"LATE_PUNCH_IN": {"reason": "Traffic jam"}},
            },
            format="json",
        )
        self.assertEqual(res_partial.status_code, 400)

        # 2. Non-hard-failure code (warning or unknown) -> 400
        res_warn = self.client.put(
            "/v1/admin/attendance/day",
            {
                "driver_id": self.driver.id,
                "date": self.bad_date.isoformat(),
                "status": "present",
                "waivers": {
                    "LATE_PUNCH_IN": {"reason": "Traffic"},
                    "MOCK_GPS": {"reason": "Phone glitch"},
                    "CATEGORY_MISMATCH": {"reason": "Not a hard failure"},
                },
            },
            format="json",
        )
        self.assertEqual(res_warn.status_code, 400)

        # 3. Empty waiver reason -> 400
        res_empty = self.client.put(
            "/v1/admin/attendance/day",
            {
                "driver_id": self.driver.id,
                "date": self.bad_date.isoformat(),
                "status": "present",
                "waivers": {
                    "LATE_PUNCH_IN": {"reason": "   "},
                    "MOCK_GPS": {"reason": "Phone glitch"},
                },
            },
            format="json",
        )
        self.assertEqual(res_empty.status_code, 400)

        # 4. All hard failures waived -> 200, creates resolutions + 1 AuditLog
        res_ok = self.client.put(
            "/v1/admin/attendance/day",
            {
                "driver_id": self.driver.id,
                "date": self.bad_date.isoformat(),
                "status": "present",
                "waivers": {
                    "LATE_PUNCH_IN": {"reason": "Traffic jam"},
                    "MOCK_GPS": {"reason": "Verified on call", "allowance_mode": "prorated"},
                },
            },
            format="json",
        )
        self.assertEqual(res_ok.status_code, 200)
        self.prev_day.refresh_from_db()
        self.assertEqual(self.prev_day.status, "present")

        resolutions = {r.flag_type: r for r in AttendanceFlagResolution.objects.filter(driver=self.driver, date=self.bad_date)}
        self.assertEqual(set(resolutions.keys()), {"LATE_PUNCH_IN", "MOCK_GPS"})
        self.assertEqual(resolutions["LATE_PUNCH_IN"].action, "WAIVE")
        self.assertEqual(resolutions["LATE_PUNCH_IN"].reason, "Traffic jam")
        self.assertEqual(resolutions["LATE_PUNCH_IN"].old_values, {"status": "review"})
        self.assertEqual(resolutions["LATE_PUNCH_IN"].new_values, {"allowance_mode": "full"})
        self.assertEqual(resolutions["MOCK_GPS"].new_values, {"allowance_mode": "prorated"})

        logs = AuditLog.objects.filter(target_type="attendance_master", target_id=self.prev_day.id)
        self.assertEqual(logs.count(), 1)
        self.assertIn("waivers", logs.first().details)

    def test_day_update_top_level_reason_fallback(self):
        res = self.client.put(
            "/v1/admin/attendance/day",
            {
                "driver_id": self.driver.id,
                "date": self.bad_date.isoformat(),
                "status": "present",
                "reason": "Supervisor approved",
            },
            format="json",
        )
        self.assertEqual(res.status_code, 200)
        self.assertTrue(
            AttendanceFlagResolution.objects.filter(
                driver=self.driver, date=self.bad_date, flag_type="MANUAL_WAIVER", reason="Supervisor approved"
            ).exists()
        )

    def test_bulk_update_items_with_waivers_and_updates_alias(self):
        # Working day with no shift -> NO_SHIFT hard failure
        d_no_shift = date(2026, 12, 9)

        # Atomic rollback when one item fails validation
        res_fail = self.client.put(
            "/v1/admin/attendance/days",
            {
                "items": [
                    {
                        "driver_id": self.driver.id,
                        "date": self.bad_date.isoformat(),
                        "status": "present",
                        "waivers": {
                            "LATE_PUNCH_IN": {"reason": "Traffic"},
                            "MOCK_GPS": {"reason": "Verified", "allowance_mode": "none"},
                        },
                    },
                    {
                        "driver_id": self.driver.id,
                        "date": d_no_shift.isoformat(),
                        "status": "present",
                    },
                ]
            },
            format="json",
        )
        self.assertEqual(res_fail.status_code, 400)
        self.prev_day.refresh_from_db()
        self.assertEqual(self.prev_day.status, "review")
        self.assertEqual(AttendanceFlagResolution.objects.count(), 0)

        # Valid bulk update using "items" with waivers
        res_items = self.client.put(
            "/v1/admin/attendance/days",
            {
                "items": [
                    {
                        "driver_id": self.driver.id,
                        "date": self.bad_date.isoformat(),
                        "status": "present",
                        "waivers": {
                            "LATE_PUNCH_IN": {"reason": "Traffic"},
                            "MOCK_GPS": {"reason": "Verified", "allowance_mode": "none"},
                        },
                    },
                    {
                        "driver_id": self.driver.id,
                        "date": d_no_shift.isoformat(),
                        "status": "absent",
                    },
                ]
            },
            format="json",
        )
        self.assertEqual(res_items.status_code, 200)
        self.assertEqual(res_items.json()["updated"], 2)
        self.assertEqual(AttendanceFlagResolution.objects.filter(driver=self.driver, date=self.bad_date, action="WAIVE").count(), 2)

        # Alias "updates" still works
        res_alias = self.client.put(
            "/v1/admin/attendance/days",
            {
                "updates": [
                    {"driver_id": self.driver.id, "date": d_no_shift.isoformat(), "status": "holiday", "note": "Local holiday"},
                ]
            },
            format="json",
        )
        self.assertEqual(res_alias.status_code, 200)
        self.assertEqual(res_alias.json()["items"][0]["status"], "holiday")

        # "leave" is no longer an allowed attendance status
        res_leave = self.client.put(
            "/v1/admin/attendance/day",
            {"driver_id": self.driver.id, "date": d_no_shift.isoformat(), "status": "leave"},
            format="json",
        )
        self.assertEqual(res_leave.status_code, 400)

    def test_day_update_invalid_driver_id_and_bulk_non_object_return_400(self):
        for bad_driver_id in ("not-an-int", True):
            res = self.client.put(
                "/v1/admin/attendance/day",
                {"driver_id": bad_driver_id, "date": self.bad_date.isoformat(), "status": "absent"},
                format="json",
            )
            self.assertEqual(res.status_code, 400)

        res_bulk = self.client.put(
            "/v1/admin/attendance/days",
            {"items": ["not-an-object"]},
            format="json",
        )
        self.assertEqual(res_bulk.status_code, 400)

    def test_day_update_preserves_existing_note_when_reason_empty(self):
        self.prev_day.note = "Existing note"
        self.prev_day.save(update_fields=["note"])

        res_keep = self.client.put(
            "/v1/admin/attendance/day",
            {"driver_id": self.driver.id, "date": self.bad_date.isoformat(), "status": "absent"},
            format="json",
        )
        self.assertEqual(res_keep.status_code, 200)
        self.prev_day.refresh_from_db()
        self.assertEqual(self.prev_day.note, "Existing note")

        res_overwrite = self.client.put(
            "/v1/admin/attendance/day",
            {"driver_id": self.driver.id, "date": self.bad_date.isoformat(), "status": "absent", "reason": "Updated note"},
            format="json",
        )
        self.assertEqual(res_overwrite.status_code, 200)
        self.prev_day.refresh_from_db()
        self.assertEqual(self.prev_day.note, "Updated note")


class DutyOvertimeRulebookTests(TestCase):
    def setUp(self):
        self.branch = Branch.objects.create(name="OT Branch", code="OTB")
        self.cat = RideCategory.objects.create(
            branch=self.branch,
            name="OT Cat",
            type="CORPORATE",
            shift_start="07:00",
            shift_end="16:00",
            duty_hours=Decimal("9.00"),
        )
        self.driver = Driver.objects.create(
            emp_id="DRV-OT-01",
            name="OT Driver",
            mobile="9999900099",
            branch=self.branch,
            category=self.cat,
            ride_category=self.cat.name,
            is_active=True,
        )
        AttendanceConfig.objects.create(
            scope="global",
            scope_id=None,
            default_shift_start="07:00",
            default_shift_end="16:00",
            default_duty_hours=Decimal("9.00"),
            start_window_mins=10,
            allowed_shortfall_mins=15,
            overtime_review_threshold_mins=120,
        )
        self.target_date = date(2026, 3, 10)

    def _make_shift(self, start_h, start_m, end_h, end_m, status=ShiftStatus.CLOSED):
        tz = ZoneInfo("Asia/Kolkata")
        p_in = datetime.combine(self.target_date, datetime.min.time().replace(hour=start_h, minute=start_m), tzinfo=tz)
        p_out = datetime.combine(self.target_date, datetime.min.time().replace(hour=end_h, minute=end_m), tzinfo=tz)
        return ShiftPunch.objects.create(
            driver=self.driver,
            date=self.target_date,
            status=status,
            punch_in_at=p_in,
            punch_out_at=p_out,
        )

    def test_early_punch_in(self):
        self._make_shift(6, 30, 16, 0)
        att = evaluate_driver_day_attendance(self.driver, self.target_date)
        self.assertEqual(att.duty_minutes, 540)
        self.assertEqual(att.overtime_minutes, 30)
        self.assertEqual(att.status, "present")

    def test_late_punch_in_completing_duty(self):
        self._make_shift(7, 20, 16, 50)
        att = evaluate_driver_day_attendance(self.driver, self.target_date)
        self.assertEqual(att.duty_minutes, 570)
        self.assertEqual(att.overtime_minutes, 30)
        self.assertIn("LATE_PUNCH_IN", att.reason_codes)
        self.assertEqual(att.status, "review")

    def test_normal_day(self):
        self._make_shift(7, 0, 16, 0)
        att = evaluate_driver_day_attendance(self.driver, self.target_date)
        self.assertEqual(att.duty_minutes, 540)
        self.assertEqual(att.overtime_minutes, 0)
        self.assertEqual(att.status, "present")

    def test_excess_overtime(self):
        self._make_shift(7, 0, 18, 30)
        att = evaluate_driver_day_attendance(self.driver, self.target_date)
        self.assertEqual(att.duty_minutes, 690)
        self.assertEqual(att.overtime_minutes, 150)
        self.assertIn("OVERTIME_EXCESS", att.reason_codes)
        self.assertEqual(att.status, "review")

    def test_auto_closed_shift(self):
        self._make_shift(6, 30, 16, 30, status=ShiftStatus.AUTO_CLOSED)
        att = evaluate_driver_day_attendance(self.driver, self.target_date)
        self.assertEqual(att.duty_minutes, 540)
        self.assertEqual(att.overtime_minutes, 0)
        self.assertIn("AUTO_CLOSED_SHIFT", att.reason_codes)
        self.assertEqual(att.status, "review")


class RulebookAlignmentTests(TestCase):
    def setUp(self):
        cache.clear()
        self.branch = Branch.objects.create(name="Delhi")
        self.other_branch = Branch.objects.create(name="Jaipur")
        self.cat = RideCategory.objects.create(
            name="Corp 9h",
            branch=self.branch,
            reporting_from="09:00",
            reporting_to="18:00",
            working_hours_display="9 h 0 m",
        )
        self.other_cat = RideCategory.objects.create(
            name="STR 9h",
            branch=self.branch,
            reporting_from="09:00",
            reporting_to="18:00",
            working_hours_display="9 h 0 m",
        )
        self.driver = Driver.objects.create(
            name="Suresh",
            mobile="9876543299",
            password_hash=hash_password("Driver@123"),
            branch=self.branch,
            category=self.cat,
            must_change_password=False,
        )
        self.work_date = date(2026, 5, 11)  # Monday
        self.sunday_date = date(2026, 5, 10)  # Sunday

    def _make_shift(self, target_date, h1, m1, h2, m2, **kwargs):
        p_in = datetime(target_date.year, target_date.month, target_date.day, h1, m1, tzinfo=IST)
        p_out = datetime(target_date.year, target_date.month, target_date.day, h2, m2, tzinfo=IST)
        return ShiftPunch.objects.create(
            driver=self.driver,
            business_date=target_date,
            shift_no=1,
            punch_in_at=p_in,
            punch_out_at=p_out,
            status=ShiftStatus.CLOSED,
            **kwargs,
        )

    def test_gps_low_accuracy_warning_when_duty_complete_and_hard_when_incomplete(self):
        from apps.attendance.models import AttendanceConfig

        AttendanceConfig.objects.create(scope="global", gps_accuracy_limit_m=30)
        self._make_shift(self.work_date, 9, 0, 18, 0, in_accuracy_m=45.0)
        att = evaluate_driver_day_attendance(self.driver, self.work_date)
        self.assertEqual(att.status, "present")
        self.assertNotIn("GPS_LOW_ACCURACY", att.reason_codes)

        # Incomplete duty -> GPS_LOW_ACCURACY becomes hard failure
        ShiftPunch.objects.all().delete()
        self._make_shift(self.work_date, 9, 0, 14, 0, in_accuracy_m=45.0)
        att2 = evaluate_driver_day_attendance(self.driver, self.work_date)
        self.assertEqual(att2.status, "review")
        self.assertIn("GPS_LOW_ACCURACY", att2.reason_codes)

    def test_mock_gps_respects_mock_gps_always_review(self):
        from apps.attendance.models import AttendanceConfig

        cfg = AttendanceConfig.objects.create(scope="global", mock_gps_always_review=True)
        self._make_shift(self.work_date, 9, 0, 18, 0, in_is_mocked=True)
        att = evaluate_driver_day_attendance(self.driver, self.work_date)
        self.assertEqual(att.status, "review")
        self.assertIn("MOCK_GPS", att.reason_codes)

        cfg.mock_gps_always_review = False
        cfg.save()
        cache.clear()
        att2 = evaluate_driver_day_attendance(self.driver, self.work_date)
        self.assertEqual(att2.status, "present")
        self.assertNotIn("MOCK_GPS", att2.reason_codes)

    def test_sunday_no_work_is_weekly_off(self):
        att = evaluate_driver_day_attendance(self.driver, self.sunday_date)
        self.assertEqual(att.status, "weekly_off")

    def test_holiday_category_global_and_legacy_branch(self):
        from apps.attendance.models import HolidayList

        # Category-specific holiday
        h_cat = HolidayList.objects.create(date=self.work_date, name="Cat Holiday")
        h_cat.categories.add(self.cat)
        self.assertTrue(inspect_driver_day_constraints(self.driver, self.work_date)["is_holiday"])

        # Other category only -> does not apply
        h_cat.categories.set([self.other_cat])
        self.assertFalse(inspect_driver_day_constraints(self.driver, self.work_date)["is_holiday"])
        h_cat.delete()

        # Global holiday (no categories, no branch)
        h_global = HolidayList.objects.create(date=self.work_date, name="Global Holiday")
        self.assertTrue(inspect_driver_day_constraints(self.driver, self.work_date)["is_holiday"])
        h_global.delete()

        # Legacy branch holiday
        HolidayList.objects.create(date=self.work_date, name="Branch Holiday", branch=self.branch)
        self.assertTrue(inspect_driver_day_constraints(self.driver, self.work_date)["is_holiday"])

    def test_offday_worked_is_hard_failure_review(self):
        self._make_shift(self.sunday_date, 9, 0, 18, 0)
        att = evaluate_driver_day_attendance(self.driver, self.sunday_date)
        self.assertEqual(att.status, "review")
        self.assertIn("OFFDAY_WORKED", att.reason_codes)

    def test_apply_attendance_day_update_allows_weekly_off(self):
        from apps.attendance.views import _apply_attendance_day_update

        admin = AdminUser.objects.create(
            name="Admin",
            mobile="9999988888",
            password_hash=hash_password("Admin@123"),
            role=AdminRole.SUPER_ADMIN,
        )
        result, err = _apply_attendance_day_update(
            admin,
            {"driver_id": self.driver.id, "date": self.sunday_date.isoformat(), "status": "weekly_off"},
        )
        self.assertIsNone(err)
        self.assertEqual(result["status"], "weekly_off")

    def test_approved_leave_no_work_is_absent_with_covered_by_leave(self):
        from apps.attendance.models import DriverLeave

        DriverLeave.objects.create(driver=self.driver, date=self.work_date, status="approved")
        att_leave = evaluate_driver_day_attendance(self.driver, self.work_date)
        self.assertEqual(att_leave.status, "absent")
        self.assertTrue(att_leave.covered_by_leave)

        other_work_date = date(2026, 12, 9)
        att_absent = evaluate_driver_day_attendance(self.driver, other_work_date)
        self.assertEqual(att_absent.status, "absent")
        self.assertFalse(att_absent.covered_by_leave)

    def test_leave_status_rejected_by_day_update(self):
        from apps.attendance.views import _apply_attendance_day_update

        admin = AdminUser.objects.create(
            name="Admin2",
            mobile="9999988887",
            password_hash=hash_password("Admin@123"),
            role=AdminRole.SUPER_ADMIN,
        )
        result, err = _apply_attendance_day_update(
            admin,
            {"driver_id": self.driver.id, "date": self.work_date.isoformat(), "status": "leave"},
        )
        self.assertIsNone(result)
        self.assertEqual(err.status_code, 400)
