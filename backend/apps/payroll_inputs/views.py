from datetime import date
from decimal import Decimal
from django.db import transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.authentication import AdminJWTAuthentication
from apps.accounts.rbac import RBACPermission, get_allowed_branches, has_perm, is_branch_allowed, is_super_admin
from apps.core.mongo import get_mongo_db, upsert_versioned_rule
from apps.core.scoping import apply_branch_and_category_scope, parse_iso_date
from apps.drivers.models import Driver
from apps.payroll_inputs.models import (
    AllowanceType,
    DriverLoan,
    FinalSettlement,
    HoldStatus,
    LoanStatus,
    PayrollArrear,
    PayrollGroup,
    ReimbursementClaim,
    SalaryHold,
)
from apps.payroll_inputs.services import generate_loan_schedule


class PayrollGroupListCreateView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not has_perm(request.user, "view_payroll_inputs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        qs = apply_branch_and_category_scope(
            PayrollGroup.objects.select_related("branch", "category").filter(is_active=True),
            request.user,
            allow_null_branch=True,
        )
        return Response([
            {"id": g.id, "name": g.name, "branch_id": g.branch_id, "category_id": g.category_id, "pay_cycle_day": g.pay_cycle_day}
            for g in qs
        ])

    def post(self, request):
        if not has_perm(request.user, "edit_payroll_inputs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        name = (request.data.get("name") or "").strip()
        if not name:
            return Response({"detail": "name is required."}, status=status.HTTP_400_BAD_REQUEST)
        branch_id = request.data.get("branch_id")
        if branch_id and not is_branch_allowed(request.user, int(branch_id)):
            return Response({"detail": "Branch not permitted."}, status=status.HTTP_403_FORBIDDEN)
        g = PayrollGroup.objects.create(
            name=name,
            branch_id=int(branch_id) if branch_id else None,
            category_id=request.data.get("category_id"),
            pay_cycle_day=int(request.data.get("pay_cycle_day", 1)),
        )
        return Response({"id": g.id, "name": g.name}, status=status.HTTP_201_CREATED)


class AllowanceTypeListCreateView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not has_perm(request.user, "view_payroll_inputs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        return Response([
            {"id": a.id, "code": a.code, "name": a.name, "is_taxable": a.is_taxable}
            for a in AllowanceType.objects.filter(is_active=True).order_by("name")
        ])

    def post(self, request):
        if not has_perm(request.user, "edit_payroll_inputs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        name = (request.data.get("name") or "").strip()
        code = (request.data.get("code") or name.upper().replace(" ", "_")).strip()
        if not name or not code:
            return Response({"detail": "name and code are required."}, status=status.HTTP_400_BAD_REQUEST)
        a = AllowanceType.objects.create(code=code, name=name, is_taxable=bool(request.data.get("is_taxable", True)))
        return Response({"id": a.id, "code": a.code, "name": a.name}, status=status.HTTP_201_CREATED)


class MongoSalaryConfigView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not has_perm(request.user, "view_payroll_inputs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        docs = list(get_mongo_db()["salary_configs"].find({"is_active": True}, {"_id": 0}))
        return Response(docs)

    def post(self, request):
        if not has_perm(request.user, "edit_payroll_inputs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        scope = (request.data.get("scope") or "driver").strip()
        scope_id = request.data.get("scope_id")
        eff = parse_iso_date(request.data.get("effective_from"), "effective_from") or date.today()
        try:
            doc = upsert_versioned_rule("salary_configs", scope, scope_id, request.data, eff, request.user.id)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(doc, status=status.HTTP_201_CREATED)


class MongoTaxRuleView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not has_perm(request.user, "view_payroll_inputs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        docs = list(get_mongo_db()["tax_regime_rules"].find({"is_active": True}, {"_id": 0}))
        return Response(docs)

    def post(self, request):
        if not has_perm(request.user, "edit_payroll_inputs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        scope = (request.data.get("scope") or "global").strip()
        scope_id = request.data.get("scope_id")
        if scope == "global" and not is_super_admin(request.user):
            return Response({"detail": "Only super_admin can edit global tax rules."}, status=status.HTTP_403_FORBIDDEN)
        eff = parse_iso_date(request.data.get("effective_from"), "effective_from") or date.today()
        try:
            doc = upsert_versioned_rule("tax_regime_rules", scope, scope_id, request.data, eff, request.user.id)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(doc, status=status.HTTP_201_CREATED)


class LoanListCreateView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not has_perm(request.user, "view_payroll_inputs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        qs = apply_branch_and_category_scope(
            DriverLoan.objects.select_related("driver", "driver__branch").all(),
            request.user,
            branch_field="driver__branch_id",
            category_field="driver__ride_category_id",
        )
        return Response([
            {
                "id": l.id,
                "loan_code": l.loan_code,
                "driver_id": l.driver_id,
                "driver_name": l.driver.name,
                "principal": float(l.principal),
                "interest_rate": float(l.interest_rate),
                "installments": l.installments,
                "monthly_emi": float(l.monthly_emi),
                "repaid_amount": float(l.repaid_amount),
                "balance_amount": float(l.balance_amount),
                "status": l.status,
                "disbursed_at": l.disbursed_at.isoformat(),
            }
            for l in qs
        ])

    def post(self, request):
        if not has_perm(request.user, "edit_payroll_inputs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        drv = Driver.objects.filter(id=int(request.data["driver_id"])).first()
        if not drv or not is_branch_allowed(request.user, drv.branch_id):
            return Response({"detail": "Driver not found or not permitted."}, status=status.HTTP_404_NOT_FOUND)
        principal = Decimal(str(request.data["principal"]))
        rate = Decimal(str(request.data.get("interest_rate", "0")))
        installments = int(request.data["installments"])
        disbursed = parse_iso_date(request.data.get("disbursed_at") or request.data.get("disbursed_date"), "disbursed_at") or date.today()
        code = request.data.get("loan_code") or f"LN-{drv.id}-{int(timezone.now().timestamp()) % 100000}"

        with transaction.atomic():
            loan = DriverLoan.objects.create(
                loan_code=code,
                driver=drv,
                principal=principal,
                interest_rate=rate,
                installments=installments,
                monthly_emi=Decimal("0.00"),
                balance_amount=principal,
                status=LoanStatus.ACTIVE,
                disbursed_at=disbursed,
            )
            generate_loan_schedule(loan)
        return Response({"id": loan.id, "loan_code": loan.loan_code, "monthly_emi": float(loan.monthly_emi), "balance_amount": float(loan.balance_amount)}, status=status.HTTP_201_CREATED)


class LoanScheduleView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request, loan_id: int):
        if not has_perm(request.user, "view_payroll_inputs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        loan = DriverLoan.objects.select_related("driver").filter(id=loan_id).first()
        if not loan or not is_branch_allowed(request.user, loan.driver.branch_id):
            return Response({"detail": "Loan not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response({
            "loan_code": loan.loan_code,
            "status": loan.status,
            "balance_amount": float(loan.balance_amount),
            "schedule": [
                {
                    "installment_no": s.installment_no,
                    "due_month": s.due_month,
                    "principal_paid": float(s.principal_paid),
                    "interest_paid": float(s.interest_paid),
                    "total_emi": float(s.total_emi),
                    "remaining_balance": float(s.remaining_balance),
                    "status": s.status,
                }
                for s in loan.schedule.all()
            ],
        })


class SalaryHoldListCreateView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not has_perm(request.user, "view_payroll_inputs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        qs = apply_branch_and_category_scope(
            SalaryHold.objects.select_related("driver").all(),
            request.user,
            branch_field="driver__branch_id",
            category_field="driver__ride_category_id",
        )
        return Response([
            {"id": h.id, "driver_id": h.driver_id, "driver_name": h.driver.name, "effective_pay_month": h.effective_pay_month, "reason": h.reason, "status": h.status}
            for h in qs
        ])

    def post(self, request):
        if not has_perm(request.user, "edit_payroll_inputs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        drv = Driver.objects.filter(id=int(request.data["driver_id"])).first()
        if not drv or not is_branch_allowed(request.user, drv.branch_id):
            return Response({"detail": "Driver not found."}, status=status.HTTP_404_NOT_FOUND)
        hold = SalaryHold.objects.create(
            driver=drv,
            effective_pay_month=int(request.data["effective_pay_month"]),
            reason=request.data.get("reason", "Hold"),
            status=HoldStatus.HELD,
            added_by=request.user,
        )
        return Response({"id": hold.id, "status": hold.status}, status=status.HTTP_201_CREATED)
