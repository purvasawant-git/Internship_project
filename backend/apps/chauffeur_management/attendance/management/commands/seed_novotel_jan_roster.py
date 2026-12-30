from __future__ import annotations

from datetime import date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.accounts.models import Branch, User, UserType
from apps.categories.models import RideCategory
from apps.chauffeur_management.attendance.models import AttendanceMaster
from apps.chauffeur_management.attendance.rulebook import FLAG_MOCK_GPS, ist_today
from apps.chauffeur_management.leave.models import DriverLeave, LeaveDurationType, LeaveStatus, OffdayAllowanceRule
from apps.core.crypto import encrypt_sensitive_field
from apps.core.mongo import get_mongo_db, is_mongo_available
from apps.drivers.models import Driver, EmployeeProfile
from apps.payroll_inputs.models import (
    ArrearStatus,
    ClaimStatus,
    DriverLoan,
    DriverSalaryPackage,
    ExpenseType,
    LoanStatus,
    PayrollArrear,
    ReimbursementClaim,
)
from apps.payroll_inputs.services import add_months, generate_loan_schedule
from apps.payroll_processing.models import PayrollRun, PayrollRunStatus
from apps.payroll_processing.services import run_monthly_payroll
from apps.shifts.models import ShiftPunch, ShiftStatus

IST = ZoneInfo("Asia/Kolkata")

# Day (1..30) -> non-P exceptions; everyone else among DR1..DR10 is 'P'
ROSTER_EXCEPTIONS: dict[int, dict[str, str]] = {
    1: {"DR1": "W", "DR4": "OFF"},
    2: {"DR9": "OFF", "DR2": "F"},
    3: {"DR7": "OFF", "DR10": "A"},
    4: {"DR2": "OFF", "DR5": "OFF"},
    5: {"DR10": "OFF", "DR6": "A"},
    6: {"DR8": "OFF", "DR9": "A"},
    7: {"DR3": "OFF", "DR6": "W"},
    8: {"DR1": "OFF", "DR5": "A"},
    9: {"DR9": "OFF", "DR5": "F"},
    10: {"DR4": "OFF", "DR7": "OFF"},
    11: {"DR2": "OFF", "DR4": "A"},
    12: {"DR10": "OFF", "DR7": "A"},
    13: {"DR5": "OFF", "DR8": "W"},
    14: {"DR3": "OFF", "DR1": "A"},
    15: {"DR1": "OFF", "DR6": "A"},
    16: {"DR6": "OFF", "DR9": "OFF", "DR8": "F"},
    17: {"DR4": "OFF", "DR2": "A"},
    18: {"DR2": "OFF", "DR5": "A"},
    19: {"DR7": "OFF", "DR10": "W"},
    20: {"DR5": "OFF", "DR1": "A"},
    21: {"DR3": "OFF", "DR4": "A"},
    22: {"DR1": "OFF", "DR8": "OFF"},
    23: {"DR6": "OFF", "DR1": "F"},
    24: {"DR4": "OFF", "DR3": "A"},
    25: {"DR2": "OFF", "DR9": "W"},
    26: {"DR7": "OFF", "DR9": "A"},
    27: {"DR5": "OFF", "DR2": "A"},
    28: {"DR3": "W", "DR10": "OFF"},
    29: {"DR8": "OFF", "DR1": "A"},
    30: {"DR6": "OFF", "DR1": "A"},
}

DRIVER_PROFILES = {
    "DR1": {
        "name": "DR1 - Rajesh Kumar",
        "doj": date(2024, 3, 15),
        "gender": "Male",
        "disabled": False,
        "blood": "O+",
        "basic": 14500, "hra": 2500, "conv": 1600, "other": 400, "ot": 60,
        "lat": 19.1075, "lng": 72.8263, "addr": "Novotel Juhu Beach, Mumbai", "live_status": "Online", "speed": 0,
        "leave_day": 14, "leave_type": "CL",
    },
    "DR2": {
        "name": "DR2 - Amit Sharma",
        "doj": date(2024, 7, 1),
        "gender": "Male",
        "disabled": False,
        "blood": "A+",
        "basic": 16000, "hra": 3000, "conv": 1600, "other": 900, "ot": 65,
        "lat": 19.1197, "lng": 72.8464, "addr": "Andheri West, Mumbai", "live_status": "On Trip", "speed": 34,
        "leave_day": 17, "leave_type": "SL",
    },
    "DR3": {
        "name": "DR3 - Suresh Patil",
        "doj": date(2025, 1, 10),
        "gender": "Male",
        "disabled": False,
        "blood": "B+",
        "basic": 12500, "hra": 2000, "conv": 1200, "other": 300, "ot": 55,
        "lat": 19.0896, "lng": 72.8656, "addr": "Chhatrapati Shivaji Airport T2, Mumbai", "live_status": "On Trip", "speed": 42,
        "leave_day": None, "leave_type": None,
    },
    "DR4": {
        "name": "DR4 - Vikram Singh",
        "doj": date(2025, 4, 20),
        "gender": "Male",
        "disabled": True,
        "blood": "AB+",
        "basic": 17500, "hra": 3500, "conv": 1600, "other": 900, "ot": 70,
        "lat": 19.0607, "lng": 72.8362, "addr": "Bandra West, Mumbai", "live_status": "Online", "speed": 0,
        "leave_day": 11, "leave_type": "CL",
    },
    "DR5": {
        "name": "DR5 - Manoj Yadav",
        "doj": date(2025, 8, 5),
        "gender": "Male",
        "disabled": False,
        "blood": "O-",
        "basic": 15000, "hra": 2800, "conv": 1600, "other": 600, "ot": 60,
        "lat": 19.0653, "lng": 72.8682, "addr": "Bandra Kurla Complex (BKC), Mumbai", "live_status": "On Trip", "speed": 28,
        "leave_day": 8, "leave_type": "SL",
    },
    "DR6": {
        "name": "DR6 - Deepak Verma",
        "doj": date(2025, 11, 12),
        "gender": "Male",
        "disabled": False,
        "blood": "B-",
        "basic": 13500, "hra": 2200, "conv": 1500, "other": 300, "ot": 58,
        "lat": 19.1176, "lng": 72.9060, "addr": "Powai Hiranandani, Mumbai", "live_status": "Online", "speed": 0,
        "leave_day": 5, "leave_type": "CL",
    },
    "DR7": {
        "name": "DR7 - Sanjay Nair",
        "doj": date(2026, 2, 1),
        "gender": "Male",
        "disabled": False,
        "blood": "A-",
        "basic": 18000, "hra": 4000, "conv": 1600, "other": 1400, "ot": 75,
        "lat": 19.0176, "lng": 72.8562, "addr": "Dadar TT Circle, Mumbai", "live_status": "Offline", "speed": 0,
        "leave_day": 12, "leave_type": "SL",
    },
    "DR8": {
        "name": "DR8 - Pradeep Joshi",
        "doj": date(2026, 5, 18),
        "gender": "Male",
        "disabled": False,
        "blood": "O+",
        "basic": 14000, "hra": 2500, "conv": 1600, "other": 400, "ot": 62,
        "lat": 19.0022, "lng": 72.8156, "addr": "Worli Sea Face, Mumbai", "live_status": "Offline", "speed": 0,
        "leave_day": None, "leave_type": None,
    },
    "DR9": {
        "name": "DR9 - Sunita Devi",
        "doj": date(2026, 8, 10),
        "gender": "Female",
        "disabled": False,
        "blood": "AB-",
        "basic": 15500, "hra": 3000, "conv": 1600, "other": 900, "ot": 64,
        "lat": 18.9932, "lng": 72.8265, "addr": "Lower Parel, Mumbai", "live_status": "Offline", "speed": 0,
        "leave_day": 6, "leave_type": "CL",
    },
    "DR10": {
        "name": "DR10 - Ramesh Pawar",
        "doj": date(2026, 10, 1),
        "gender": "Male",
        "disabled": False,
        "blood": "B+",
        "basic": 13000, "hra": 2000, "conv": 1500, "other": 500, "ot": 52,
        "lat": 19.1663, "lng": 72.8526, "addr": "Goregaon East, Mumbai", "live_status": "Offline", "speed": 0,
        "leave_day": None, "leave_type": None,
    },
}


class Command(BaseCommand):
    help = "Seed DR1..DR10 under Novotel Mumbai with varied DOJ, salary, leaves, GPS locations, loans, arrears & payroll."

    def add_arguments(self, parser):
        parser.add_argument("--year", type=int, default=2026)
        parser.add_argument("--month", type=int, default=12)

    def handle(self, *args, **options):
        year = int(options["year"])
        month = int(options["month"])
        pay_month_int = year * 100 + month
        admin_user = User.objects.filter(user_type=UserType.ADMIN).order_by("id").first()

        branch = Branch.objects.filter(name__iexact="MUMBAI").first()
        if not branch:
            branch = Branch.objects.create(name="MUMBAI", state="Maharashtra", is_active=True)

        category = RideCategory.objects.filter(branch=branch, name__icontains="NOVOTEL").first()
        if not category:
            category = RideCategory.objects.create(
                branch=branch,
                name="STR- NOVOTEL",
                shift_hours=Decimal("9.00"),
                overtime_threshold_hours=Decimal("9.00"),
                is_active=True,
            )

        with transaction.atomic():
            if not OffdayAllowanceRule.objects.filter(
                branch=branch, effective_from__lte=date(year, month, 1)
            ).exists():
                OffdayAllowanceRule.objects.create(
                    branch=branch,
                    offday_special_allowance=Decimal("300.00"),
                    effective_from=date(year, month, 1),
                )

            drivers: dict[str, Driver] = {}
            for idx in range(1, 11):
                code = f"DR{idx}"
                cfg = DRIVER_PROFILES[code]
                mobile = f"98000000{idx:02d}"
                user, _ = User.objects.get_or_create(
                    username=mobile,
                    defaults={
                        "mobile": mobile,
                        "user_type": UserType.DRIVER,
                        "is_active": True,
                    },
                )
                drv = Driver.objects.filter(user=user).first()
                if not drv:
                    drv = Driver.objects.create(
                        user=user,
                        name=cfg["name"],
                        mobile=mobile,
                        branch=branch,
                        ride_category=category,
                        is_active=True,
                    )
                else:
                    drv.name = cfg["name"]
                    drv.branch = branch
                    drv.ride_category = category
                    drv.is_active = True
                    drv.save(update_fields=["name", "branch", "ride_category", "is_active"])

                EmployeeProfile.objects.update_or_create(
                    driver=drv,
                    defaults={
                        "doj": cfg["doj"],
                        "gender": cfg["gender"],
                        "is_disabled": cfg["disabled"],
                        "blood_group": cfg["blood"],
                        "address": cfg["addr"],
                        "pan_number_enc": encrypt_sensitive_field(f"ABCDE10{idx:02d}F"),
                        "pf_number_enc": encrypt_sensitive_field(f"MH/MUM/0010{idx:02d}"),
                    },
                )

                DriverSalaryPackage.objects.filter(driver=drv).delete()
                DriverSalaryPackage.objects.create(
                    driver=drv,
                    basic=Decimal(str(cfg["basic"])),
                    hra=Decimal(str(cfg["hra"])),
                    convenience=Decimal(str(cfg["conv"])),
                    other_allowance=Decimal(str(cfg["other"])),
                    overtime_rate=Decimal(str(cfg["ot"])),
                    effective_from=date(year, month, 1),
                )

                ShiftPunch.objects.filter(driver=drv).delete()
                AttendanceMaster.objects.filter(driver=drv).delete()
                DriverLeave.objects.filter(driver=drv).delete()
                PayrollArrear.objects.filter(driver=drv).delete()
                ReimbursementClaim.objects.filter(driver=drv).delete()
                for ln in DriverLoan.objects.filter(driver=drv):
                    ln.schedule.all().delete()
                DriverLoan.objects.filter(driver=drv).delete()

                drivers[code] = drv

            ot_variants = [
                Decimal("0.50"),  # 30 mins
                Decimal("1.25"),  # 1 hr 15 mins
                Decimal("2.00"),  # 2 hrs
                Decimal("2.75"),  # 2 hrs 45 mins
            ]
            counts = {"P": 0, "OT": 0, "W": 0, "A": 0, "OFF": 0, "F": 0}
            today_d = ist_today()

            for day_num in range(1, 31):
                cur_date = date(year, month, day_num)
                day_exc = ROSTER_EXCEPTIONS.get(day_num, {})
                p_codes = [f"DR{i}" for i in range(1, 11) if day_exc.get(f"DR{i}", "P") == "P"]
                rotated_p = p_codes[(day_num - 1) % len(p_codes):] + p_codes[:(day_num - 1) % len(p_codes)]
                ot_map = {code: ot_variants[i] for i, code in enumerate(rotated_p[:4])}

                for idx in range(1, 11):
                    code = f"DR{idx}"
                    cfg = DRIVER_PROFILES[code]
                    drv = drivers[code]
                    mark = day_exc.get(code, "P")
                    ot_hrs = ot_map.get(code, Decimal("0.00")) if mark == "P" else Decimal("0.00")
                    if mark == "P" and ot_hrs > 0:
                        counts["OT"] += 1
                    else:
                        counts[mark] += 1

                    punch_in_dt = datetime.combine(cur_date, time(9, 0), tzinfo=IST)
                    total_hrs = Decimal("9.00") + ot_hrs
                    punch_out_dt = punch_in_dt + timedelta(minutes=int(total_hrs * 60))

                    # On today's date (30 Dec), keep DR1..DR6 OPEN for Live Map/List visibility
                    is_live_open = (cur_date == today_d) and (cfg["live_status"] != "Offline") and mark in ("P", "W")

                    if mark in ("P", "W", "F"):
                        ShiftPunch.objects.create(
                            driver=drv,
                            branch=branch,
                            business_date=cur_date,
                            shift_no=1,
                            punch_in_at=punch_in_dt,
                            punch_out_at=None if is_live_open else punch_out_dt,
                            in_lat=Decimal(str(cfg["lat"])),
                            in_lng=Decimal(str(cfg["lng"])),
                            out_lat=None if is_live_open else Decimal(str(cfg["lat"])),
                            out_lng=None if is_live_open else Decimal(str(cfg["lng"])),
                            status=ShiftStatus.OPEN if is_live_open else ShiftStatus.CLOSED,
                            in_flagged=(mark == "F"),
                            out_flagged=False,
                        )

                    if mark == "P":
                        AttendanceMaster.objects.create(
                            driver=drv,
                            branch=branch,
                            date=cur_date,
                            status="overtime" if ot_hrs > 0 else "present",
                            duty_hours_worked=total_hrs,
                            overtime_hours=ot_hrs,
                            worked_on_offday=False,
                            is_flagged=False,
                            flag_mask=0,
                            note=f"Roster Overtime (+{ot_hrs}h)" if ot_hrs > 0 else "Roster Present (P)",
                        )
                    elif mark == "W":
                        AttendanceMaster.objects.create(
                            driver=drv,
                            branch=branch,
                            date=cur_date,
                            status="present",
                            duty_hours_worked=Decimal("9.00"),
                            overtime_hours=Decimal("0.00"),
                            worked_on_offday=True,
                            is_flagged=False,
                            flag_mask=0,
                            note="Worked on Weekly Off (W - Extra Day)",
                        )
                    elif mark == "A":
                        AttendanceMaster.objects.create(
                            driver=drv,
                            branch=branch,
                            date=cur_date,
                            status="absent",
                            duty_hours_worked=Decimal("0.00"),
                            overtime_hours=Decimal("0.00"),
                            worked_on_offday=False,
                            is_flagged=False,
                            flag_mask=0,
                            note="Unapproved Absence (A)",
                        )
                    elif mark == "OFF":
                        AttendanceMaster.objects.create(
                            driver=drv,
                            branch=branch,
                            date=cur_date,
                            status="holiday",
                            duty_hours_worked=Decimal("0.00"),
                            overtime_hours=Decimal("0.00"),
                            worked_on_offday=False,
                            auto_marked=True,
                            is_flagged=False,
                            flag_mask=0,
                            note="Scheduled Weekly Off (OFF)",
                        )
                    elif mark == "F":
                        AttendanceMaster.objects.create(
                            driver=drv,
                            branch=branch,
                            date=cur_date,
                            status="review",
                            duty_hours_worked=Decimal("9.00"),
                            overtime_hours=Decimal("0.00"),
                            worked_on_offday=False,
                            is_flagged=True,
                            flag_mask=FLAG_MOCK_GPS,
                            flag_resolution="pending",
                            note="Flagged attendance pending review (F)",
                        )

            # Seed varied, attendance-consistent approved leaves on actual 'A' dates
            leave_count = 0
            for idx in range(1, 11):
                code = f"DR{idx}"
                cfg = DRIVER_PROFILES[code]
                if cfg["leave_day"]:
                    lv_date = date(year, month, cfg["leave_day"])
                    DriverLeave.objects.create(
                        driver=drivers[code],
                        leave_type=cfg["leave_type"],
                        from_date=lv_date,
                        to_date=lv_date,
                        days=Decimal("1.0"),
                        duration_type=LeaveDurationType.FULL_DAY,
                        status=LeaveStatus.APPROVED,
                        reason=f"Approved {cfg['leave_type']} matching roster absence",
                        created_by=admin_user,
                        approved_by=admin_user,
                    )
                    leave_count += 1

            # Seed Loans (with Dec 2026 deduction)
            for l_code, d_code, principal, months, g1_code, g2_code in [
                ("LN-NOV-001", "DR1", "12000.00", 6, "DR2", "DR3"),
                ("LN-NOV-002", "DR3", "8000.00", 4, "DR5", "DR6"),
            ]:
                loan = DriverLoan.objects.create(
                    loan_code=l_code,
                    driver=drivers[d_code],
                    principal=Decimal(principal),
                    interest_rate=Decimal("0.00"),
                    installments=months,
                    monthly_emi=Decimal("0.00"),
                    balance_amount=Decimal(principal),
                    granter_1_driver=drivers[g1_code],
                    granter_2_driver=drivers[g2_code],
                    status=LoanStatus.ACTIVE,
                    disbursed_at=date(year, month, 1),
                )
                rows = generate_loan_schedule(loan)
                base_dt = date(year, month, 1)
                for idx_row, inst_row in enumerate(rows):
                    dt = add_months(base_dt, idx_row)
                    inst_row.due_month = dt.year * 100 + dt.month
                    inst_row.save(update_fields=["due_month"])

            # Seed Reimbursements & Arrears
            ReimbursementClaim.objects.create(
                claim_code=f"CLM-{year}{month:02d}-01",
                driver=drivers["DR2"],
                expense_type=ExpenseType.TOLL,
                bill_date=date(year, month, 10),
                description="Bandra-Worli Sea Link Toll",
                claimed_amount=Decimal("450.00"),
                approved_amount=Decimal("450.00"),
                payout_pay_month=pay_month_int,
                status=ClaimStatus.APPROVED,
                approved_by=admin_user,
            )
            ReimbursementClaim.objects.create(
                claim_code=f"CLM-{year}{month:02d}-02",
                driver=drivers["DR5"],
                expense_type=ExpenseType.FUEL,
                bill_date=date(year, month, 18),
                description="CNG Refill - Andheri",
                claimed_amount=Decimal("650.00"),
                approved_amount=None,
                payout_pay_month=pay_month_int,
                status=ClaimStatus.PENDING,
            )
            PayrollArrear.objects.create(
                driver=drivers["DR6"],
                arrear_for_month=202611,
                basic_diff=Decimal("1000.00"),
                hra_diff=Decimal("200.00"),
                grand_total=Decimal("1200.00"),
                payout_pay_month=pay_month_int,
                status=ArrearStatus.PENDING,
            )

        # Best-effort MongoDB live location pings for Live Map & List
        if is_mongo_available():
            try:
                col = get_mongo_db()["driver_location_history"]
                now_utc = datetime.now(IST).astimezone(ZoneInfo("UTC"))
                for idx in range(1, 11):
                    code = f"DR{idx}"
                    cfg = DRIVER_PROFILES[code]
                    col.insert_one({
                        "driver_id": drivers[code].id,
                        "lat": cfg["lat"],
                        "lng": cfg["lng"],
                        "address": cfg["addr"],
                        "status": cfg["live_status"],
                        "speed_kmh": cfg["speed"],
                        "heading": (idx * 35) % 360,
                        "is_mocked": False,
                        "ts": now_utc - timedelta(minutes=idx * 2),
                    })
            except Exception as exc:
                self.stdout.write(self.style.WARNING(f"Mongo live ping seed skipped: {exc}"))

        # Recompute unlocked December payroll run if admin exists
        if admin_user:
            existing_locked = PayrollRun.objects.filter(
                pay_month=pay_month_int,
                branch=branch,
                status__in=[PayrollRunStatus.VERIFIED, PayrollRunStatus.LOCKED, PayrollRunStatus.PUBLISHED, PayrollRunStatus.PAID],
            ).exists()
            if not existing_locked:
                run_monthly_payroll(pay_month_int, branch.id, None, admin_user)

        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded {len(drivers)} Novotel Mumbai drivers for {year}-{month:02d}: "
                f"roster={counts}, approved_leaves={leave_count}, GPS+Loans+Reimbursements+Arrears+Payroll updated."
            )
        )
