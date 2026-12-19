from decimal import Decimal
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from apps.core.crypto import decrypt_sensitive_field, encrypt_sensitive_field
from apps.core.exceptions import _flatten_detail
from apps.accounts.models import AdminUser, Branch
from apps.categories.models import RideCategory
from apps.drivers.models import Driver
from apps.shifts.models import ShiftPunch, ShiftStatus
from apps.chauffeur_management.attendance.models import AttendanceMaster


class CoreEndpointsTests(TestCase):
    def test_root_and_health(self):
        res_root = self.client.get("/")
        self.assertEqual(res_root.status_code, 200)
        self.assertEqual(res_root.json()["status"], "online")

        res_health = self.client.get("/health")
        self.assertEqual(res_health.status_code, 200)
        self.assertEqual(res_health.json(), {"status": "ok", "service": "AutoRiders Driver Attendance API"})

    def test_heartbeats_and_app_config(self):
        for url in ("/v1/heartbeat", "/v1/auth/heartbeat"):
            res = self.client.get(url)
            self.assertEqual(res.status_code, 200)
            self.assertEqual(res.json(), {"status": "ok"})

        res_cfg = self.client.get("/v1/config/app")
        self.assertEqual(res_cfg.status_code, 200)
        data = res_cfg.json()
        self.assertIn("heartbeat_seconds", data)
        self.assertIn("sync_seconds", data)

    def test_docs_and_schema(self):
        self.assertEqual(self.client.get("/schema").status_code, 200)
        self.assertEqual(self.client.get("/docs").status_code, 200)
        self.assertEqual(self.client.get("/redoc").status_code, 200)

    def test_flatten_detail_parity(self):
        err = ValidationError({"mobile": ["Invalid mobile number."]})
        self.assertEqual(_flatten_detail(err.detail), "mobile: Invalid mobile number.")

    @override_settings(SENSITIVE_DATA_KEY="test-separate-key-123", DEBUG=False)
    def test_sensitive_field_encryption_and_tamper_error(self):
        ct = encrypt_sensitive_field("ABCDE1234F")
        self.assertNotEqual(ct, "ABCDE1234F")
        self.assertEqual(decrypt_sensitive_field(ct), "ABCDE1234F")
        with self.assertRaises(ValueError):
            decrypt_sensitive_field("not-valid-ciphertext")

    def test_modular_models_crud_and_decimal_precision(self):
        branch = Branch.objects.create(name="Mumbai")
        admin = AdminUser.objects.create(name="Super", email="s@autoriders.in", password_hash="x", role="super_admin")
        cat = RideCategory.objects.create(name="Corporate Shift", branch=branch, duty_hours=Decimal("9.50"))
        drv = Driver.objects.create(name="Ramesh", mobile="9876543210", password_hash="x", branch=branch, category=cat)
        shift = ShiftPunch.objects.create(
            driver=drv,
            business_date=timezone.localdate(),
            punch_in_at=timezone.now(),
            in_lat=Decimal("19.076000"),
            in_lng=Decimal("72.877700"),
            status=ShiftStatus.OPEN,
        )
        day = AttendanceMaster.objects.create(
            driver=drv,
            date=timezone.localdate(),
            status="present",
            duty_hours_worked=Decimal("9.50"),
            allowance_amount=Decimal("250.75"),
            updated_by=admin,
        )
        self.assertEqual(shift.in_lat, Decimal("19.076000"))
        self.assertEqual(day.allowance_amount, Decimal("250.75"))
        self.assertEqual(admin.token_version, 0)
