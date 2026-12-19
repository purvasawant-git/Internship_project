import random
import time
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand
from django.db import transaction
from django.db.models import Count, Sum

from apps.accounts.models import (
    AdminBranchScope,
    AdminCategoryScope,
    AdminProfile,
    Branch,
    User,
    UserType,
)
from apps.chauffeur_management.attendance.models import AttendanceMaster, HolidayList
from apps.audit.models import AuditLog
from apps.categories.models import RideCategory
from apps.core.crypto import encrypt_sensitive_field
from apps.core.models import OutboxAggregateType, OutboxEvent, OutboxStatus
from apps.core.mongo import get_mongo_db, is_mongo_available
from apps.drivers.models import Driver, EmployeeProfile, EmploymentType
from apps.chauffeur_management.leave.models import DriverLeave, LeaveDurationType, LeaveStatus
from apps.payroll_inputs.models import (
    AllowanceType,
    ArrearStatus,
    ClaimStatus,
    DriverLoan,
    DriverSalaryPackage,
    ExpenseType,
    FinalSettlement,
    HoldStatus,
    InstallmentStatus,
    LoanRepaymentSchedule,
    LoanStatus,
    OCRStatus,
    PayrollArrear,
    PayrollGroup,
    ReimbursementClaim,
    SalaryHold,
    TaxRegimeRule,
    TaxRegimeSettings,
)
from apps.payroll_processing.models import (
    PaymentStatus,
    PayrollDeductionEntry,
    PayrollExtraAllowance,
    PayrollLine,
    PayrollRun,
    PayrollRunStatus,
    PayrollStageLog,
)
from apps.shifts.models import ShiftPunch, ShiftStatus


INDIAN_FIRST_NAMES = [
    "Dinesh", "Sunil", "Rajesh", "Vikram", "Suresh", "Mahesh", "Ramesh", "Anil",
    "Prakash", "Santosh", "Deepak", "Manoj", "Sanjay", "Ashok", "Vinod",
    "Arjun", "Kiran", "Nitin", "Pankaj", "Rohit", "Amit", "Sachin", "Ganesh",
    "Harish", "Yogesh", "Mukesh", "Naresh", "Rakesh", "Umesh", "hemant",
]
INDIAN_LAST_NAMES = [
    "Sharma", "Verma", "Patel", "Kulkarni", "Deshmukh", "Joshi", "Nair",
    "Reddy", "Gupta", "Yadav", "Patil", "More", "Jadhav", "Pawar", "Sawant",
    "Chauhan", "Mishra", "Tiwari", "Singh", "Kadam",
]


def _subtract_two_months(ref: date) -> date:
    month = ref.month - 2
    year = ref.year
    if month <= 0:
        month += 12
        year -= 1
    day = min(ref.day, 28)
    return date(year, month, day)


class Command(BaseCommand):
    help = "Idempotently seed demo data for AutoRiders (PostgreSQL + MongoDB)."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Clear existing demo data before seeding.")
        parser.add_argument("--seed", type=int, default=42, help="Random seed (default: 42).")
        parser.add_argument("--perf", action="store_true", help="Inflate driver count for performance testing.")

    def handle(self, *args, **options):
        rng = random.Random(options["seed"])
        is_perf = options["perf"]
        driver_count = 150 if is_perf else 30

        today = date.today()
        start_date = _subtract_two_months(today)
        end_date = today
        all_dates = []
        cur = start_date
        while cur <= end_date:
            all_dates.append(cur)
            cur += timedelta(days=1)

        if options["reset"]:
            self._reset_data()

        self.stdout.write(f"Seeding {driver_count} drivers over {len(all_dates)} days ({start_date} to {end_date})...")

        branches = self._seed_branches()
        categories = self._seed_categories(branches)
        existing_admin = User.objects.filter(user_type=UserType.ADMIN, is_active=True).first()
        super_admin = existing_admin
        payroll_mgr = existing_admin
        operator = existing_admin

        self._seed_holidays(branches, categories, super_admin, start_date, end_date)
        drivers = self._seed_drivers(driver_count, branches, categories, start_date, rng)

        att_records, shifts_created = self._seed_attendance_and_shifts(
            drivers, all_dates, operator, rng
        )
        self._seed_leaves(drivers, att_records, operator, super_admin, rng)

        payroll_runs = self._seed_payroll(
            drivers, att_records, branches, categories,
            operator, payroll_mgr, super_admin, all_dates, rng
        )
        self._seed_audit_and_outbox(super_admin, operator, drivers, payroll_runs)
        self._seed_mongo(drivers, branches, categories, att_records, super_admin, start_date, end_date, rng)

        if is_perf:
            self._run_perf_benchmarks()

        self._validate(drivers, all_dates, payroll_runs)

        self.stdout.write(self.style.SUCCESS("\n=== Demo Driver Login ==="))
        self.stdout.write(f"Driver (1st): {drivers[0].mobile} / Driver@2026 ({drivers[0].name})")

    def _reset_data(self):
        self.stdout.write("Resetting existing data and restarting IDs from 1...")
        from django.db import connection

        tables = [
            "payroll_stage_log",
            "payroll_extra_allowances",
            "payroll_deduction_entries",
            "payroll_lines",
            "payroll_runs",
            "loan_repayment_schedule",
            "driver_loans",
            "reimbursement_claims",
            "salary_holds",
            "payroll_arrears",
            "final_settlements",
            "allowance_types",
            "payroll_groups",
            "driver_leave",
            "shift_punches",
            "attendance_master",
            "holiday_list",
            "audit_log",
            "outbox_events",
            "employee_profiles",
            "drivers",
            "ride_categories",
            "branches",
        ]
        with connection.cursor() as cur:
            cur.execute(f"TRUNCATE TABLE {', '.join(tables)} RESTART IDENTITY CASCADE;")

        User.objects.filter(user_type=UserType.DRIVER).delete()

        mdb = get_mongo_db()
        for coll in [
            "attendance_audits", "attendance_configs", "salary_configs",
            "tax_regime_rules", "expense_ocr_results", "duty_analytics", "dashboard_metrics",
        ]:
            mdb[coll].delete_many({})

    def _seed_branches(self):
        branch_specs = [
            ("Mumbai Central", "Maharashtra"),
            ("Pune Hinjewadi", "Maharashtra"),
            ("Delhi Aerocity", "Delhi"),
            ("Bengaluru Whitefield", "Karnataka"),
            ("Hyderabad Hitech City", "Telangana"),
        ]
        branches = []
        for name, state in branch_specs:
            b, _ = Branch.objects.get_or_create(name=name, defaults={"state": state, "is_active": True})
            branches.append(b)
        return branches

    def _seed_categories(self, branches):
        categories = []
        for b in branches:
            for ctype in ("STR", "Corporate"):
                cname = f"{b.name} - {ctype}"
                cat, _ = RideCategory.objects.get_or_create(
                    name=cname,
                    branch=b,
                    defaults={
                        "type": ctype,
                        "reporting_from": "09:00",
                        "reporting_to": "18:00",
                        "working_hours_display": "9h 0m",
                        "duty_hours": Decimal("9.00"),
                        "allowances": {"food": 150, "night": 200},
                        "is_active": True,
                    },
                )
                categories.append(cat)
        return categories

    def _seed_admins(self, branches, categories):
        role_specs = [
            ("super_admin", "admin@autoriders.in", "Super Admin"),
            ("super_admin", "superadmin2@autoriders.in", "Co-Admin Rajesh"),
            ("branch_admin", "branch.mumbai@autoriders.in", "Mumbai Branch Admin"),
            ("branch_admin", "branch.pune@autoriders.in", "Pune Branch Admin"),
            ("branch_admin", "branch.delhi@autoriders.in", "Delhi Branch Admin"),
            ("operator", "operator1@autoriders.in", "Fleet Operator 1"),
            ("operator", "operator2@autoriders.in", "Fleet Operator 2"),
            ("operator", "operator3@autoriders.in", "Fleet Operator 3"),
            ("payroll_manager", "payroll1@autoriders.in", "Payroll Manager 1"),
            ("payroll_manager", "payroll2@autoriders.in", "Payroll Manager 2"),
            ("viewer", "viewer1@autoriders.in", "Audit Viewer 1"),
            ("viewer", "viewer2@autoriders.in", "Audit Viewer 2"),
        ]
        by_role = {r: [] for r in ["super_admin", "branch_admin", "operator", "payroll_manager", "viewer"]}
        for idx, (role, email, name) in enumerate(role_specs):
            user, created = User.objects.get_or_create(
                username=email,
                defaults={
                    "email": email,
                    "user_type": UserType.ADMIN,
                    "is_active": True,
                    "is_staff": role == "super_admin",
                },
            )
            if created:
                user.set_password("Admin@2026")
                user.save()
            grp, _ = Group.objects.get_or_create(name=role)
            user.groups.add(grp)

            profile, _ = AdminProfile.objects.get_or_create(
                user=user,
                defaults={
                    "name": name,
                    "mobile": f"9810000{idx:03d}",
                    "branch": branches[idx % len(branches)],
                },
            )
            if role != "super_admin":
                AdminBranchScope.objects.get_or_create(admin_profile=profile, branch=branches[idx % len(branches)])
                AdminCategoryScope.objects.get_or_create(
                    admin_profile=profile, ride_category=categories[idx % len(categories)]
                )
            by_role[role].append(user)
        return by_role

    def _seed_holidays(self, branches, categories, super_admin, start_date, end_date):
        national = [
            (date(start_date.year, 10, 20), "Dussehra"),
            (date(start_date.year, 11, 1), "Rajyotsava"),
            (date(start_date.year, 11, 8), "Diwali"),
            (date(start_date.year, 11, 15), "Guru Nanak Jayanti"),
        ]
        for hdate, hname in national:
            HolidayList.objects.get_or_create(
                date=hdate,
                branch=None,
                ride_category=None,
                defaults={"name": hname, "is_national": True, "created_by": super_admin},
            )
        # Branch & category holidays to reach >= 12 rows
        for i in range(8):
            hdate = start_date + timedelta(days=(i * 7 + 3) % max(1, (end_date - start_date).days))
            b = branches[i % len(branches)] if i % 2 == 0 else None
            c = categories[i % len(categories)] if i % 2 == 1 else None
            HolidayList.objects.get_or_create(
                date=hdate,
                branch=b,
                ride_category=c,
                defaults={
                    "name": f"Regional Holiday {i + 1}",
                    "is_national": False,
                    "created_by": super_admin,
                },
            )

    def _seed_drivers(self, count, branches, categories, start_date, rng):
        drivers = []
        used_names = set()
        for i in range(count):
            if i == 0:
                name = "Dinesh Sharma"
            elif i == 1:
                name = "Sunil Verma"
            else:
                fn = INDIAN_FIRST_NAMES[i % len(INDIAN_FIRST_NAMES)].capitalize()
                ln = INDIAN_LAST_NAMES[(i * 3) % len(INDIAN_LAST_NAMES)]
                name = f"{fn} {ln}"
                if name in used_names:
                    name = f"{fn} {ln} {i}"
            used_names.add(name)
            mobile = f"98200{i:05d}"

            user, created = User.objects.get_or_create(
                username=mobile,
                defaults={"mobile": mobile, "user_type": UserType.DRIVER, "is_active": True},
            )
            if created:
                user.set_password("Driver@2026")
                user.save()

            branch = branches[i % len(branches)]
            branch_cats = [c for c in categories if c.branch_id == branch.id] or categories
            ride_cat = branch_cats[(i // len(branches)) % len(branch_cats)]

            drv, _ = Driver.objects.get_or_create(
                mobile=mobile,
                defaults={
                    "user": user,
                    "name": name,
                    "branch": branch,
                    "ride_category": ride_cat,
                    "source_company": "AutoRiders Fleet",
                    "employment_type": EmploymentType.REGULAR if i % 5 != 0 else EmploymentType.CONTRACTUAL,
                    "is_active": True,
                },
            )
            EmployeeProfile.objects.get_or_create(
                driver=drv,
                defaults={
                    "dob": date(1988 + (i % 10), (i % 12) + 1, (i % 28) + 1),
                    "doj": start_date - timedelta(days=180 + i * 10),
                    "gender": "Male",
                    "esic_is_eligible": i % 2 == 0,
                    "esic_active_until": 202703,
                    "dl_number": f"MH01{2015 + (i % 8)}{100000 + i}",
                    "dl_expiry": date(2030, 12, 31),
                    "pan_number_enc": encrypt_sensitive_field(f"ABCDE{1000 + i:04d}F"),
                    "bank_name": "HDFC Bank",
                    "bank_account_no_enc": encrypt_sensitive_field(f"501000{1000000 + i}"),
                    "bank_ifsc": "HDFC0000001",
                    "pf_number_enc": encrypt_sensitive_field(f"MHMUM{1000000 + i}"),
                },
            )
            drivers.append(drv)
        return drivers

    def _seed_attendance_and_shifts(self, drivers, all_dates, operator, rng):
        att_records = []
        shifts_created = 0
        n = len(drivers)

        for d_idx, cur_date in enumerate(all_dates):
            # Exactly 2 drivers per day are holiday, rotating
            h1 = (d_idx * 2) % n
            h2 = (d_idx * 2 + 1) % n
            holiday_idxs = {h1, h2}

            for i, drv in enumerate(drivers):
                if i in holiday_idxs:
                    status = "holiday"
                    is_flagged = False
                    flag_mask = 0
                    duty_hrs = Decimal("0.00")
                    ot_hrs = Decimal("0.00")
                    allow_amt = Decimal("0.00")
                else:
                    # Deterministic mix for Dinesh (0) and Sunil (1) + ~80/10/10 overall
                    roll = (d_idx * 7 + i * 13) % 10
                    if roll == 0:
                        status = "absent"
                        is_flagged = False
                        flag_mask = 0
                        duty_hrs = Decimal("0.00")
                        ot_hrs = Decimal("0.00")
                        allow_amt = Decimal("0.00")
                    elif roll == 1:
                        status = "review"
                        is_flagged = True
                        flag_mask = 1 if (d_idx + i) % 2 == 0 else 2
                        duty_hrs = Decimal("8.50")
                        ot_hrs = Decimal("0.00")
                        allow_amt = Decimal("150.00")
                    else:
                        is_ot = (d_idx + i) % 4 == 0
                        status = "overtime" if is_ot else "present"
                        is_flagged = False
                        flag_mask = 0
                        duty_hrs = Decimal("10.50") if is_ot else Decimal("9.00")
                        ot_hrs = Decimal("1.50") if is_ot else Decimal("0.00")
                        allow_amt = Decimal("250.00") if is_ot else Decimal("150.00")

                att, _ = AttendanceMaster.objects.get_or_create(
                    driver=drv,
                    date=cur_date,
                    defaults={
                        "branch": drv.branch,
                        "status": status,
                        "duty_hours_worked": duty_hrs,
                        "overtime_hours": ot_hrs,
                        "allowance_amount": allow_amt,
                        "allowance_details": {"food": 150} if allow_amt > 0 else None,
                        "is_flagged": is_flagged,
                        "flag_mask": flag_mask,
                        "auto_marked": True,
                        "updated_by": operator,
                        "evaluated_at": datetime.combine(cur_date, datetime.min.time(), tzinfo=timezone.utc) + timedelta(hours=20),
                    },
                )
                att_records.append(att)

                if status in ("present", "overtime", "review"):
                    pin = datetime.combine(cur_date, datetime.min.time(), tzinfo=timezone.utc) + timedelta(hours=9)
                    is_open_today = cur_date == date.today() and i % 2 == 0
                    pout = None if (is_open_today or (status == "review" and (d_idx + i) % 2 == 0)) else pin + timedelta(hours=float(duty_hrs))
                    shift_status = ShiftStatus.OPEN if pout is None else ShiftStatus.CLOSED
                    is_mocked = status == "review" and pout is not None
                    _, s_created = ShiftPunch.objects.get_or_create(
                        driver=drv,
                        business_date=cur_date,
                        shift_no=1,
                        defaults={
                            "branch": drv.branch,
                            "punch_in_at": pin,
                            "punch_out_at": pout,
                            "in_lat": Decimal("19.076000"),
                            "in_lng": Decimal("72.877700"),
                            "in_accuracy_m": 12.5,
                            "in_is_mocked": is_mocked,
                            "in_flagged": status == "review",
                            "out_lat": Decimal("19.076100") if pout else None,
                            "out_lng": Decimal("72.877800") if pout else None,
                            "out_accuracy_m": 15.0 if pout else None,
                            "status": shift_status,
                            "category": drv.ride_category.name if drv.ride_category else None,
                        },
                    )
                    if s_created:
                        shifts_created += 1

        return att_records, shifts_created

    def _seed_leaves(self, drivers, att_records, operator, super_admin, rng):
        absent_records = [a for a in att_records if a.status == "absent"]
        for idx, att in enumerate(absent_records[:15]):
            DriverLeave.objects.get_or_create(
                driver=att.driver,
                from_date=att.date,
                to_date=att.date,
                defaults={
                    "leave_type": "CL" if idx % 2 == 0 else "SL",
                    "days": Decimal("1.0"),
                    "duration_type": LeaveDurationType.FULL_DAY,
                    "status": LeaveStatus.AVAILED,
                    "reason": "Personal / Medical leave",
                    "created_by": att.driver.user,
                    "approved_by": super_admin,
                    "approved_at": datetime.combine(att.date, datetime.min.time(), tzinfo=timezone.utc),
                },
            )
            if not att.covered_by_leave:
                att.covered_by_leave = True
                att.save(update_fields=["covered_by_leave"])

    def _seed_payroll(self, drivers, att_records, branches, categories, operator, payroll_mgr, super_admin, all_dates, rng):
        pg, _ = PayrollGroup.objects.get_or_create(
            name="Standard Monthly Fleet",
        )
        AllowanceType.objects.get_or_create(code="FOOD", defaults={"name": "Food Allowance"})
        AllowanceType.objects.get_or_create(code="NIGHT", defaults={"name": "Night Allowance"})

        # Distinct YYYYMM months in range (Oct, Nov, Dec)
        months = sorted({d.year * 100 + d.month for d in all_dates})
        target_statuses = {}
        if len(months) >= 3:
            target_statuses[months[0]] = PayrollRunStatus.PUBLISHED
            target_statuses[months[1]] = PayrollRunStatus.LOCKED
            target_statuses[months[2]] = PayrollRunStatus.DRAFT
        else:
            for m in months:
                target_statuses[m] = PayrollRunStatus.DRAFT

        runs = []
        for pm in months:
            final_status = target_statuses[pm]
            run, created = PayrollRun.objects.get_or_create(
                pay_month=pm,
                branch=None,
                payroll_group=pg,
                defaults={"status": PayrollRunStatus.DRAFT, "created_by": operator},
            )
            if not created and run.status in (PayrollRunStatus.LOCKED, PayrollRunStatus.PUBLISHED):
                runs.append(run)
                continue

            total_gross = Decimal("0.00")
            total_ded = Decimal("0.00")
            total_net = Decimal("0.00")

            for drv in drivers:
                m_atts = [a for a in att_records if a.driver_id == drv.id and (a.date.year * 100 + a.date.month) == pm]
                present_days = sum(1 for a in m_atts if a.status in ("present", "overtime", "review"))
                ot_hours = sum((a.overtime_hours for a in m_atts), Decimal("0.00"))
                extra_allow = sum((a.allowance_amount or Decimal("0.00") for a in m_atts), Decimal("0.00"))

                days_pay = (Decimal(present_days) * Decimal("800.00")).quantize(Decimal("0.01"))
                ot_pay = (ot_hours * Decimal("120.00")).quantize(Decimal("0.01"))
                gross = (days_pay + extra_allow + ot_pay).quantize(Decimal("0.01"))
                deductions = Decimal("500.00") if gross > Decimal("500.00") else Decimal("0.00")
                net = (gross - deductions).quantize(Decimal("0.01"))

                PayrollLine.objects.update_or_create(
                    run=run,
                    driver=drv,
                    defaults={
                        "pay_month": pm,
                        "branch": drv.branch,
                        "ride_category": drv.ride_category,
                        "days_pay": days_pay,
                        "att_gross_pay": days_pay,
                        "extra_allowances_total": extra_allow,
                        "total_ot": ot_pay,
                        "total_gross_payout": gross,
                        "total_deductions": deductions,
                        "net_pay": net,
                        "package_snapshot": {"daily_rate": "800.00", "ot_rate": "120.00"},
                        "attendance_snapshot": {"present_days": present_days, "ot_hours": str(ot_hours)},
                        "payment_status": PaymentStatus.PAID if final_status == PayrollRunStatus.PUBLISHED else PaymentStatus.PENDING,
                    },
                )
                total_gross += gross
                total_ded += deductions
                total_net += net

            run.total_drivers = len(drivers)
            run.total_gross = total_gross
            run.total_deductions = total_ded
            run.total_net_pay = total_net
            run.save(update_fields=["total_drivers", "total_gross", "total_deductions", "total_net_pay"])

            # Maker-checker stage logs before locking
            if final_status in (PayrollRunStatus.LOCKED, PayrollRunStatus.PUBLISHED):
                PayrollStageLog.objects.get_or_create(
                    run=run, from_stage=PayrollRunStatus.DRAFT, to_stage=PayrollRunStatus.VERIFIED,
                    defaults={"admin": payroll_mgr, "note": "Verified by payroll manager"},
                )
                run.status = PayrollRunStatus.LOCKED
                run.locked_by = super_admin
                run.locked_at = datetime.now(timezone.utc)
                if final_status == PayrollRunStatus.PUBLISHED:
                    run.status = PayrollRunStatus.PUBLISHED
                    run.published_at = datetime.now(timezone.utc)
                run.save()
                PayrollStageLog.objects.get_or_create(
                    run=run, from_stage=PayrollRunStatus.VERIFIED, to_stage=final_status,
                    defaults={"admin": super_admin, "note": f"Transitioned to {final_status}"},
                )
            runs.append(run)

        # Extra allowances, deductions, loans, claims, holds, arrears, settlements
        draft_run = runs[-1]
        # Seed PostgreSQL DriverSalaryPackage & TaxRegimeRule/Settings idempotently
        for idx, drv in enumerate(drivers):
            DriverSalaryPackage.objects.get_or_create(
                driver=drv,
                defaults={
                    "basic": Decimal(str(11500 + (idx % 5) * 500)),
                    "hra": Decimal(str(2300 + (idx % 4) * 250)),
                    "convenience": Decimal("1600.00"),
                    "other_allowance": Decimal(str(5000 + (idx % 6) * 400)),
                },
            )
        TaxRegimeSettings.objects.get_or_create(id=1)
        for b in branches:
            if not TaxRegimeRule.objects.filter(branch=b, is_active=True).exists():
                label = f"{b.name} ({b.state})" if b.state else b.name
                TaxRegimeRule.objects.create(
                    branch=b,
                    branch_state=label,
                    pt_config={"operator": "Greater than", "threshold": 7500, "rate": 2.0, "gender": "Male"},
                )

        for idx, drv in enumerate(drivers[:5]):
            PayrollExtraAllowance.objects.get_or_create(
                run=draft_run, pay_month=draft_run.pay_month, driver=drv, allowance_code="BONUS",
                defaults={"amount": Decimal("500.00"), "remarks": "Performance bonus", "created_by": payroll_mgr},
            )
            PayrollDeductionEntry.objects.get_or_create(
                run=draft_run, pay_month=draft_run.pay_month, driver=drv, deduction_type="ADVANCE",
                defaults={"amount": Decimal("250.00"), "reason": "Advance recovery", "created_by": payroll_mgr},
            )
            loan, _ = DriverLoan.objects.get_or_create(
                driver=drv,
                loan_code=f"LN-{drv.id:04d}-01",
                defaults={
                    "principal": Decimal("5000.00"),
                    "monthly_emi": Decimal("1000.00"),
                    "balance_amount": Decimal("4000.00"),
                    "installments": 5,
                    "status": LoanStatus.ACTIVE,
                    "disbursed_at": all_dates[0],
                },
            )
            LoanRepaymentSchedule.objects.get_or_create(
                loan=loan, installment_no=1,
                defaults={
                    "due_month": draft_run.pay_month,
                    "principal_paid": Decimal("1000.00"),
                    "total_emi": Decimal("1000.00"),
                    "remaining_balance": Decimal("4000.00"),
                    "status": InstallmentStatus.SCHEDULED,
                },
            )
            ReimbursementClaim.objects.get_or_create(
                driver=drv, claim_code=f"CLM-{drv.id:04d}-01",
                defaults={
                    "expense_type": ExpenseType.FUEL,
                    "bill_date": all_dates[-1],
                    "claimed_amount": Decimal("350.00"),
                    "approved_amount": Decimal("350.00"),
                    "payout_pay_month": draft_run.pay_month,
                    "ocr_status": OCRStatus.COMPLETED,
                    "status": ClaimStatus.APPROVED,
                    "approved_by": payroll_mgr,
                },
            )

        SalaryHold.objects.get_or_create(
            driver=drivers[2], effective_pay_month=draft_run.pay_month,
            defaults={"reason": "KYC verification pending", "status": HoldStatus.HELD, "added_by": payroll_mgr},
        )
        PayrollArrear.objects.get_or_create(
            driver=drivers[3], arrear_for_month=runs[0].pay_month, payout_pay_month=draft_run.pay_month,
            defaults={"basic_diff": Decimal("400.00"), "grand_total": Decimal("400.00"), "status": ArrearStatus.PENDING},
        )
        FinalSettlement.objects.get_or_create(
            driver=drivers[4],
            defaults={
                "leaving_date": all_dates[-1],
                "earned_salary": Decimal("12000.00"),
                "net_pay": Decimal("12000.00"),
                "processed_by": payroll_mgr,
            },
        )
        return runs

    def _seed_audit_and_outbox(self, super_admin, operator, drivers, payroll_runs):
        if AuditLog.objects.count() < 12:
            for i in range(12):
                AuditLog.objects.create(
                    admin=super_admin if i % 2 == 0 else operator,
                    action="SEED_DEMO_ACTION",
                    target_type="Driver",
                    target_id=drivers[i % len(drivers)].id,
                    details={"note": f"Demo audit entry {i + 1}"},
                )
        if OutboxEvent.objects.count() < 12:
            for i in range(12):
                OutboxEvent.objects.create(
                    aggregate_type=OutboxAggregateType.ATTENDANCE,
                    aggregate_id=drivers[i % len(drivers)].id,
                    event_type="ATTENDANCE_EVALUATED",
                    payload={"driver_id": drivers[i % len(drivers)].id, "seq": i + 1},
                    status=OutboxStatus.PROCESSED,
                    processed_at=datetime.now(timezone.utc),
                )

    def _seed_mongo(self, drivers, branches, categories, att_records, super_admin, start_date, end_date, rng):
        if not is_mongo_available():
            self.stdout.write(self.style.WARNING("MongoDB unavailable; skipping Mongo seed."))
            return
        mdb = get_mongo_db()
        if mdb["attendance_audits"].count_documents({}) == 0:
            audits = []
            for a in att_records[:20]:
                audits.append({
                    "driver_id": a.driver_id,
                    "date": a.date.isoformat(),
                    "event_type": "FLAG_WAIVED" if a.is_flagged else "AUTO_EVALUATED",
                    "admin_id": super_admin.id,
                    "created_at": datetime.now(timezone.utc),
                })
            if audits:
                mdb["attendance_audits"].insert_many(audits)

        mdb["attendance_configs"].update_one(
            {"scope": "global", "scope_id": None},
            {"$setOnInsert": {"scope": "global", "scope_id": None, "rules": {"geofence_radius_m": 100.0}}},
            upsert=True,
        )
        mdb["salary_configs"].update_one(
            {"scope": "global", "scope_id": None},
            {"$setOnInsert": {"scope": "global", "scope_id": None, "daily_rate": 800.0, "ot_rate": 120.0}},
            upsert=True,
        )
        mdb["tax_regime_rules"].update_one(
            {"scope": "global", "scope_id": None},
            {"$setOnInsert": {"scope": "global", "scope_id": None, "pf_pct": 12.0, "esic_pct": 0.75}},
            upsert=True,
        )
        if mdb["expense_ocr_results"].count_documents({}) == 0:
            mdb["expense_ocr_results"].insert_one({
                "driver_id": drivers[0].id,
                "amount": 350.0,
                "status": "COMPLETED",
                "created_at": datetime.now(timezone.utc),
            })
        if mdb["duty_analytics"].count_documents({}) == 0:
            mdb["duty_analytics"].insert_one({
                "ts": datetime.now(timezone.utc),
                "driver_id": drivers[0].id,
                "duty_hours": 9.0,
            })
        if mdb["dashboard_metrics"].count_documents({}) == 0:
            mdb["dashboard_metrics"].insert_one({
                "ts": datetime.now(timezone.utc),
                "branch_id": branches[0].id,
                "active_drivers": len(drivers),
            })

    def _run_perf_benchmarks(self):
        t0 = time.perf_counter()
        _ = list(AttendanceMaster.objects.values("status").annotate(cnt=Count("id")))
        t1 = time.perf_counter()
        _ = list(PayrollLine.objects.values("pay_month").annotate(net=Sum("net_pay")))
        t2 = time.perf_counter()
        self.stdout.write(f"\n[PERF] Attendance rows: {AttendanceMaster.objects.count()} | Query: {(t1 - t0)*1000:.2f} ms")
        self.stdout.write(f"[PERF] Payroll lines  : {PayrollLine.objects.count()} | Query: {(t2 - t1)*1000:.2f} ms")

    def _validate(self, drivers, all_dates, payroll_runs):
        self.stdout.write("\n=== Validation Checks ===")
        expected_att = len(drivers) * len(all_dates)
        actual_att = AttendanceMaster.objects.filter(driver__in=drivers, date__in=all_dates).count()
        self._report("One attendance row per driver per day", actual_att == expected_att, f"{actual_att}/{expected_att}")

        bad_holidays = (
            AttendanceMaster.objects.filter(driver__in=drivers, date__in=all_dates, status="holiday")
            .values("date")
            .annotate(cnt=Count("id"))
            .exclude(cnt=2)
            .count()
        )
        self._report("Exactly 2 holidays per day", bad_holidays == 0, f"bad_days={bad_holidays}")

        non_hol = AttendanceMaster.objects.filter(driver__in=drivers, date__in=all_dates).exclude(status="holiday")
        total_nh = non_hol.count() or 1
        abs_pct = non_hol.filter(status="absent").count() * 100.0 / total_nh
        rev_pct = non_hol.filter(status="review").count() * 100.0 / total_nh
        self._report("Status mix ~80/10/10", 5.0 <= abs_pct <= 15.0 and 5.0 <= rev_pct <= 15.0, f"absent={abs_pct:.1f}%, review={rev_pct:.1f}%")

        bad_punches = ShiftPunch.objects.filter(
            driver__in=drivers,
            business_date__in=AttendanceMaster.objects.filter(
                driver__in=drivers, status__in=["absent", "holiday"]
            ).values("date"),
        ).filter(
            driver_id__in=AttendanceMaster.objects.filter(status__in=["absent", "holiday"]).values("driver_id")
        )
        # Exact per-(driver, date) check:
        invalid_punch_pairs = 0
        for sp in ShiftPunch.objects.filter(driver__in=drivers, business_date__in=all_dates).only("driver_id", "business_date"):
            st = AttendanceMaster.objects.filter(driver_id=sp.driver_id, date=sp.business_date).values_list("status", flat=True).first()
            if st in ("absent", "holiday"):
                invalid_punch_pairs += 1
        self._report("Punches match status (no punches on absent/holiday)", invalid_punch_pairs == 0, f"invalid={invalid_punch_pairs}")

        reconcile_ok = True
        for run in payroll_runs:
            agg = run.lines.aggregate(g=Sum("total_gross_payout"), d=Sum("total_deductions"), n=Sum("net_pay"))
            if (agg["g"] or Decimal("0.00")) != run.total_gross or (agg["n"] or Decimal("0.00")) != run.total_net_pay:
                reconcile_ok = False
        self._report("Payroll reconciles (run totals == line sums)", reconcile_ok)

        orphan_drivers = Driver.objects.filter(user__isnull=True).count()
        self._report("No orphan FKs (drivers -> user)", orphan_drivers == 0)

        dups = AttendanceMaster.objects.values("driver_id", "date").annotate(c=Count("id")).filter(c__gt=1).count()
        self._report("No duplicates on re-run", dups == 0)

    def _report(self, label, ok, detail=""):
        tag = self.style.SUCCESS("PASS") if ok else self.style.ERROR("FAIL")
        suffix = f" ({detail})" if detail else ""
        self.stdout.write(f"[{tag}] {label}{suffix}")
