from datetime import datetime, timedelta, timezone as dt_timezone
from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import AdminRole, AdminUser, Branch
from apps.accounts.security import hash_password
from apps.chauffeur_management.attendance.models import AttendanceConfig, AttendanceMaster
from apps.chauffeur_management.attendance.rulebook import IST
from apps.categories.models import RideCategory
from apps.drivers.models import Driver
from apps.shifts.models import ShiftPunch, ShiftStatus
from apps.shifts.tasks import auto_close_stale_shifts_task


class ShiftEndpointsParityTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.b1 = Branch.objects.create(name="Mumbai")
        self.cat = RideCategory.objects.create(
            name="Corporate",
            branch=self.b1,
            working_hours_display="9 h 30 m",
        )
        self.driver = Driver.objects.create(
            name="Ramesh",
            mobile="9876543210",
            password_hash=hash_password("Driver@123"),
            branch=self.b1,
            category=self.cat,
            must_change_password=False,
        )
        self.admin = AdminUser.objects.create(
            name="Super",
            email="super@autoriders.in",
            password_hash=hash_password("Super@123"),
            role=AdminRole.SUPER_ADMIN,
        )

    def _auth_driver(self):
        res = self.client.post("/v1/auth/login", {"mobile": "9876543210", "password": "Driver@123"}, format="json")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.json()['access_token']}")

    def _auth_admin(self):
        res = self.client.post("/v1/admin/auth/login", {"email": "super@autoriders.in", "password": "Super@123"}, format="json")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.json()['access_token']}")

    def test_driver_punch_in_cancel_and_history(self):
        self._auth_driver()
        today_res = self.client.get("/v1/attendance/today")
        self.assertEqual(today_res.status_code, 200)
        self.assertTrue(today_res.json()["can_punch_in"])

        pin = self.client.post(
            "/v1/attendance/punch-in",
            {"latitude": 19.076, "longitude": 72.8777, "accuracy_m": 10.0, "is_mocked": False, "client_request_id": "req-1"},
            format="json",
        )
        self.assertEqual(pin.status_code, 200)
        # Idempotent retry
        pin2 = self.client.post(
            "/v1/attendance/punch-in",
            {"latitude": 19.076, "longitude": 72.8777, "accuracy_m": 10.0, "is_mocked": False, "client_request_id": "req-1"},
            format="json",
        )
        self.assertEqual(pin2.status_code, 200)
        self.assertEqual(pin.json()["shift"]["id"], pin2.json()["shift"]["id"])

        # Freeze window prevents immediate punch-out
        pout_early = self.client.post("/v1/attendance/punch-out", {"latitude": 19.076, "longitude": 72.8777}, format="json")
        self.assertEqual(pout_early.status_code, 409)

        # Cancel within window succeeds
        cancel = self.client.post("/v1/attendance/cancel-punch", {"reason": "mistake"}, format="json")
        self.assertEqual(cancel.status_code, 200)
        self.assertEqual(self.client.get("/v1/attendance/history").status_code, 200)

    def test_admin_manual_shift_after_cancel_and_csv_export(self):
        self._auth_admin()
        ShiftPunch.objects.create(
            driver=self.driver,
            business_date=timezone.localdate(),
            shift_no=1,
            punch_in_at=timezone.now() - timedelta(hours=10),
            status=ShiftStatus.CANCELLED,
        )
        res = self.client.post(
            "/v1/admin/shifts",
            {
                "driver_id": self.driver.id,
                "business_date": timezone.localdate().isoformat(),
                "punch_in_at": (timezone.now() - timedelta(hours=9)).isoformat(),
                "punch_out_at": timezone.now().isoformat(),
                "reason": "Manual entry after cancel",
            },
            format="json",
        )
        self.assertEqual(res.status_code, 201)

        # CSV export must not crash on working_hours_display="9 h 30 m"
        csv_res = self.client.get("/v1/admin/reports/attendance.csv")
        self.assertEqual(csv_res.status_code, 200)
        self.assertIn(b"9.5h", csv_res.content)

    def test_admin_shifts_filters_pagination_and_counts(self):
        self._auth_admin()
        b2 = Branch.objects.create(name="Pune")
        d2 = Driver.objects.create(
            id=777,
            name="Suresh",
            mobile="9123456789",
            password_hash=hash_password("Driver@123"),
            branch=b2,
            category=self.cat,
            must_change_password=False,
        )
        today = timezone.localdate()
        yesterday = today - timedelta(days=1)
        now = timezone.now()

        # In-range shifts for b1 (self.driver) and b2 (d2)
        ShiftPunch.objects.create(
            driver=self.driver, business_date=today, shift_no=1,
            punch_in_at=now - timedelta(hours=2), status=ShiftStatus.OPEN, in_flagged=True,
        )
        ShiftPunch.objects.create(
            driver=self.driver, business_date=yesterday, shift_no=1,
            punch_in_at=now - timedelta(days=1, hours=9), punch_out_at=now - timedelta(days=1),
            status=ShiftStatus.CLOSED, out_flagged=True,
        )
        ShiftPunch.objects.create(
            driver=d2, business_date=today, shift_no=1,
            punch_in_at=now - timedelta(hours=5), punch_out_at=now - timedelta(hours=1),
            status=ShiftStatus.CLOSED,
        )
        # Out-of-range shift (older)
        ShiftPunch.objects.create(
            driver=self.driver, business_date=today - timedelta(days=5), shift_no=1,
            punch_in_at=now - timedelta(days=5, hours=4), status=ShiftStatus.OPEN,
        )

        # Date range + page_size + counts before pagination & status filter
        res = self.client.get(
            f"/v1/admin/shifts?date_from={yesterday.isoformat()}&date_to={today.isoformat()}&page_size=2&status=OPEN"
        )
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["page_size"], 2)
        self.assertEqual(data["limit"], 2)
        self.assertEqual(data["total"], 1)
        self.assertEqual(data["total_pages"], 1)
        self.assertEqual(len(data["items"]), 1)
        self.assertEqual(data["counts"], {"all": 3, "open": 1, "completed": 2, "flagged": 2})

        # Search by name (case-insensitive), mobile, and driver ID + limit alias
        res_name = self.client.get(f"/v1/admin/shifts?search=ram&date_from={yesterday.isoformat()}&limit=1")
        self.assertEqual(res_name.status_code, 200)
        self.assertEqual(res_name.json()["total"], 2)
        self.assertEqual(res_name.json()["total_pages"], 2)
        self.assertEqual(res_name.json()["page_size"], 1)
        self.assertEqual(len(res_name.json()["items"]), 1)

        res_mobile = self.client.get(f"/v1/admin/shifts?search=912345&date_from={yesterday.isoformat()}")
        self.assertEqual(res_mobile.status_code, 200)
        self.assertEqual(res_mobile.json()["total"], 1)
        self.assertEqual(res_mobile.json()["counts"], {"all": 1, "open": 0, "completed": 1, "flagged": 0})

        res_id = self.client.get(f"/v1/admin/shifts?search={d2.id}&date_from={yesterday.isoformat()}")
        self.assertEqual(res_id.status_code, 200)
        self.assertEqual(res_id.json()["total"], 1)

        # Branch scoping via branch_id
        res_b1 = self.client.get(f"/v1/admin/shifts?branch_id={self.b1.id}&date_from={yesterday.isoformat()}")
        self.assertEqual(res_b1.status_code, 200)
        self.assertEqual(res_b1.json()["counts"], {"all": 2, "open": 1, "completed": 1, "flagged": 2})

    def test_auto_close_stale_endpoint_and_celery_task(self):
        self._auth_admin()
        # Configure shift 08:00 + 8h = 16:00 IST, auto_close_after_shift_end_mins = 60 -> cutoff 17:00 IST
        AttendanceConfig.objects.create(
            scope="branch",
            scope_id=str(self.b1.id),
            default_shift_start="08:00",
            default_duty_hours="8.00",
            auto_close_after_shift_end_mins=60,
        )
        cache.clear()

        stale_date = timezone.localdate() - timedelta(days=2)
        stale_in = datetime(stale_date.year, stale_date.month, stale_date.day, 8, 0, tzinfo=IST).astimezone(dt_timezone.utc)
        expected_sched_end = datetime(stale_date.year, stale_date.month, stale_date.day, 16, 0, tzinfo=IST).astimezone(dt_timezone.utc)

        stale_shift = ShiftPunch.objects.create(
            driver=self.driver,
            business_date=stale_date,
            shift_no=1,
            punch_in_at=stale_in,
            status=ShiftStatus.OPEN,
        )

        # Future shift should NOT be closed
        future_date = timezone.localdate() + timedelta(days=2)
        d2 = Driver.objects.create(
            name="Fresh",
            mobile="9111111111",
            password_hash=hash_password("Driver@123"),
            branch=self.b1,
            category=self.cat,
            must_change_password=False,
        )
        fresh_shift = ShiftPunch.objects.create(
            driver=d2,
            business_date=future_date,
            shift_no=1,
            punch_in_at=datetime(future_date.year, future_date.month, future_date.day, 8, 0, tzinfo=IST).astimezone(dt_timezone.utc),
            status=ShiftStatus.OPEN,
        )

        res = self.client.post("/v1/admin/shifts/auto-close-stale", {}, format="json")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["closed_count"], 1)

        stale_shift.refresh_from_db()
        fresh_shift.refresh_from_db()
        self.assertEqual(stale_shift.status, ShiftStatus.AUTO_CLOSED)
        self.assertEqual(stale_shift.punch_out_at, expected_sched_end)
        self.assertEqual(fresh_shift.status, ShiftStatus.OPEN)

        att = AttendanceMaster.objects.get(driver=self.driver, date=stale_date)
        self.assertEqual(att.status, "review")
        self.assertEqual(att.overtime_minutes, 0)
        self.assertIn("AUTO_CLOSED_SHIFT", att.reason_codes)

        # Locked attendance must not be overwritten when auto-closing via Celery task
        d3 = Driver.objects.create(
            name="Locked",
            mobile="9222222222",
            password_hash=hash_password("Driver@123"),
            branch=self.b1,
            category=self.cat,
            must_change_password=False,
        )
        AttendanceMaster.objects.create(
            driver=d3,
            date=stale_date,
            status="present",
            locked_by_override=True,
        )
        locked_shift = ShiftPunch.objects.create(
            driver=d3,
            business_date=stale_date,
            shift_no=1,
            punch_in_at=stale_in,
            status=ShiftStatus.OPEN,
        )

        task_res = auto_close_stale_shifts_task()
        self.assertEqual(task_res, {"closed_count": 1})
        locked_shift.refresh_from_db()
        self.assertEqual(locked_shift.status, ShiftStatus.AUTO_CLOSED)
        self.assertEqual(locked_shift.punch_out_at, expected_sched_end)
        locked_att = AttendanceMaster.objects.get(driver=d3, date=stale_date)
        self.assertEqual(locked_att.status, "present")
