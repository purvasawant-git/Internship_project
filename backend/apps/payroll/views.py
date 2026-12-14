from datetime import date
from decimal import Decimal
from django.db import transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.authentication import AdminJWTAuthentication
from apps.accounts.rbac import RBACPermission, can, get_allowed_branches, is_branch_allowed
from apps.drivers.models import Driver
from apps.payroll.models import (
    Arrear,
    DriverSalaryComponent,
    DriverSalaryProfile,
    Loan,
    LoanStatus,
    PayrollRun,
    PayrollRunStatus,
    Reimbursement,
    SalaryComponent,
    StopSalary,
)
from apps.payroll.services import generate_loan_schedule, run_monthly_payroll


class SalaryComponentListCreateView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not can(request.user, "view", "payroll"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        return Response([
            {
                "id": c.id,
                "name": c.name,
                "code": c.code,
                "component_type": c.component_type,
                "calc_type": c.calc_type,
                "default_value": float(c.default_value),
                "is_taxable": c.is_taxable,
                "is_statutory": c.is_statutory,
                "is_active": c.is_active,
            }
            for c in SalaryComponent.objects.filter(is_active=True)
        ])

    def post(self, request):
        if not can(request.user, "edit", "payroll"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        name = (request.data.get("name") or "").strip()
        code = (request.data.get("code") or name.upper().replace(" ", "_")).strip()
        if not name or not code:
            return Response({"detail": "name and code are required."}, status=status.HTTP_400_BAD_REQUEST)
        comp = SalaryComponent.objects.create(
            name=name,
            code=code,
            component_type=request.data.get("component_type", "EARNING"),
            calc_type=request.data.get("calc_type", "FIXED"),
            default_value=Decimal(str(request.data.get("default_value", "0"))),
            is_taxable=bool(request.data.get("is_taxable", True)),
            is_statutory=bool(request.data.get("is_statutory", False)),
        )
        return Response({"id": comp.id, "name": comp.name, "code": comp.code}, status=status.HTTP_201_CREATED)


class DriverSalaryProfileView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request, driver_id: int):
        if not can(request.user, "view", "payroll"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        drv = Driver.objects.filter(id=driver_id).first()
        if not drv or not is_branch_allowed(request.user, drv.branch_id):
            return Response({"detail": "Driver not found or not permitted."}, status=status.HTTP_404_NOT_FOUND)
        profile, _ = DriverSalaryProfile.objects.get_or_create(driver=drv)
        return Response({
            "driver_id": drv.id,
            "state": profile.state,
            "gender": profile.gender,
            "overtime_rate": float(profile.overtime_rate),
            "pf_applicable": profile.pf_applicable,
            "esic_applicable": profile.esic_applicable,
            "pt_applicable": profile.pt_applicable,
            "components": [
                {"component_id": c.component_id, "code": c.component.code, "name": c.component.name, "amount": float(c.amount)}
                for c in profile.components.select_related("component").all()
            ],
        })

    def put(self, request, driver_id: int):
        if not can(request.user, "edit", "payroll"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        drv = Driver.objects.filter(id=driver_id).first()
        if not drv or not is_branch_allowed(request.user, drv.branch_id):
            return Response({"detail": "Driver not found or not permitted."}, status=status.HTTP_404_NOT_FOUND)
        with transaction.atomic():
            profile, _ = DriverSalaryProfile.objects.get_or_create(driver=drv)
            for field in ("state", "gender", "pf_applicable", "esic_applicable", "pt_applicable"):
                if field in request.data:
                    setattr(profile, field, request.data[field])
            if "overtime_rate" in request.data:
                profile.overtime_rate = Decimal(str(request.data["overtime_rate"]))
            profile.save()
            for item in request.data.get("components") or []:
                DriverSalaryComponent.objects.update_or_create(
                    profile=profile,
                    component_id=int(item["component_id"]),
                    defaults={"amount": Decimal(str(item["amount"]))},
                )
        return Response({"detail": "Driver salary profile updated."})


class LoanListCreateView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not can(request.user, "view", "loans"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        qs = Loan.objects.select_related("driver", "driver__branch").all()
        allowed = get_allowed_branches(request.user)
        if allowed is not None:
            qs = qs.filter(driver__branch_id__in=allowed)
        return Response([
            {
                "id": l.id,
                "loan_code": l.loan_code,
                "driver_id": l.driver_id,
                "driver_name": l.driver.name,
                "principal": float(l.principal),
                "interest_rate": float(l.interest_rate),
                "interest_type": l.interest_type,
                "installments": l.installments,
                "monthly_emi": float(l.monthly_emi),
                "repaid_amount": float(l.repaid_amount),
                "balance": float(l.balance),
                "status": l.status,
                "disbursed_date": l.disbursed_date.isoformat(),
            }
            for l in qs
        ])

    def post(self, request):
        if not can(request.user, "create", "loans"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        drv = Driver.objects.filter(id=int(request.data["driver_id"])).first()
        if not drv or not is_branch_allowed(request.user, drv.branch_id):
            return Response({"detail": "Driver not found or not permitted."}, status=status.HTTP_404_NOT_FOUND)
        principal = Decimal(str(request.data["principal"]))
        rate = Decimal(str(request.data.get("interest_rate", "0")))
        installments = int(request.data["installments"])
        disbursed = date.fromisoformat(str(request.data.get("disbursed_date") or date.today().isoformat())[:10])
        code = request.data.get("loan_code") or f"LN-{drv.id}-{int(timezone.now().timestamp()) % 100000}"

        with transaction.atomic():
            loan = Loan.objects.create(
                loan_code=code,
                driver=drv,
                principal=principal,
                interest_rate=rate,
                interest_type=request.data.get("interest_type", "REDUCING" if rate > 0 else "NONE"),
                installments=installments,
                monthly_emi=Decimal("0.00"),
                balance=principal,
                granter_1_name=request.data.get("granter_1_name", ""),
                granter_2_name=request.data.get("granter_2_name", ""),
                status=LoanStatus.ACTIVE,
                disbursed_date=disbursed,
                created_by=request.user,
            )
            generate_loan_schedule(loan)
        return Response({"id": loan.id, "loan_code": loan.loan_code, "monthly_emi": float(loan.monthly_emi), "balance": float(loan.balance)}, status=status.HTTP_201_CREATED)


class LoanScheduleView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request, loan_id: int):
        if not can(request.user, "view", "loans"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        loan = Loan.objects.select_related("driver").filter(id=loan_id).first()
        if not loan or not is_branch_allowed(request.user, loan.driver.branch_id):
            return Response({"detail": "Loan not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response({
            "loan_code": loan.loan_code,
            "status": loan.status,
            "balance": float(loan.balance),
            "schedule": [
                {
                    "installment_no": s.installment_no,
                    "due_date": s.due_date.isoformat(),
                    "principal_component": float(s.principal_component),
                    "interest_component": float(s.interest_component),
                    "total_emi": float(s.total_emi),
                    "remaining_balance": float(s.remaining_balance),
                    "status": s.status,
                }
                for s in loan.schedule.all()
            ],
        })


class PayrollRunListCreateView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not can(request.user, "view", "payroll"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        qs = PayrollRun.objects.select_related("branch").order_by("-month")
        allowed = get_allowed_branches(request.user)
        if allowed is not None:
            qs = qs.filter(branch_id__in=allowed)
        return Response([
            {
                "id": r.id,
                "month": r.month.strftime("%Y-%m"),
                "branch_id": r.branch_id,
                "status": r.status,
                "total_gross": float(r.total_gross),
                "total_deductions": float(r.total_deductions),
                "total_net": float(r.total_net),
            }
            for r in qs
        ])

    def post(self, request):
        if not can(request.user, "run", "payroll"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        month_str = (request.data.get("month") or "")[:7]
        if not month_str:
            return Response({"detail": "month (YYYY-MM) is required."}, status=status.HTTP_400_BAD_REQUEST)
        year, month = map(int, month_str.split("-"))
        branch_id = request.data.get("branch_id")
        if branch_id and not is_branch_allowed(request.user, int(branch_id)):
            return Response({"detail": "Branch not permitted."}, status=status.HTTP_403_FORBIDDEN)
        try:
            run = run_monthly_payroll(date(year, month, 1), int(branch_id) if branch_id else None, request.user)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        return Response({
            "id": run.id,
            "month": run.month.strftime("%Y-%m"),
            "status": run.status,
            "total_gross": float(run.total_gross),
            "total_deductions": float(run.total_deductions),
            "total_net": float(run.total_net),
            "line_items_count": run.line_items.count(),
        }, status=status.HTTP_201_CREATED)


class PayrollRunDetailView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request, run_id: int):
        if not can(request.user, "view", "payroll"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        run = PayrollRun.objects.prefetch_related("line_items__driver").filter(id=run_id).first()
        if not run or (run.branch_id and not is_branch_allowed(request.user, run.branch_id)):
            return Response({"detail": "Payroll run not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response({
            "id": run.id,
            "month": run.month.strftime("%Y-%m"),
            "status": run.status,
            "total_gross": float(run.total_gross),
            "total_net": float(run.total_net),
            "line_items": [
                {
                    "driver_id": li.driver_id,
                    "driver_name": li.driver.name,
                    "paid_days": float(li.paid_days),
                    "gross_pay": float(li.gross_pay),
                    "pf_employee": float(li.pf_employee),
                    "esic_employee": float(li.esic_employee),
                    "professional_tax": float(li.professional_tax),
                    "loan_deduction": float(li.loan_deduction),
                    "total_deductions": float(li.total_deductions),
                    "net_pay": float(li.net_pay),
                    "is_stopped": li.is_stopped,
                }
                for li in run.line_items.all()
            ],
        })


class PayrollRunStatusActionView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]
    target_status = PayrollRunStatus.LOCKED

    def post(self, request, run_id: int):
        if not can(request.user, "lock", "payroll"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        run = PayrollRun.objects.filter(id=run_id).first()
        if not run:
            return Response({"detail": "Payroll run not found."}, status=status.HTTP_404_NOT_FOUND)
        run.status = self.target_status
        if self.target_status == PayrollRunStatus.LOCKED:
            run.locked_at = timezone.now()
        run.save(update_fields=["status", "locked_at"])
        return Response({"id": run.id, "status": run.status})
