from decimal import Decimal, InvalidOperation
from django.db import transaction
from django.db.models import Q
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.authentication import AdminJWTAuthentication
from apps.accounts.models import Branch
from apps.accounts.rbac import RBACPermission, get_allowed_branches, has_perm, is_branch_allowed, is_super_admin
from apps.chauffeur_management.attendance.tasks import reevaluate_on_config_change_task
from apps.chauffeur_management.leave.models import LeavePolicySetting, OffdayAllowanceRule
from apps.core.mongo import DEFAULT_ATTENDANCE_RULES, get_mongo_db, upsert_attendance_config
from apps.payroll_inputs.services import ensure_period_not_locked, parse_effective_month


class AdminAttendanceConfigView(APIView):
    """GET/PUT /v1/admin/attendance-config — backed by MongoDB attendance_configs."""
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not has_perm(request.user, "view_attendance"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        db = get_mongo_db()
        docs = list(db["attendance_configs"].find({}, {"_id": 0}))
        if not docs:
            docs = [{"scope": "global", "scope_id": None, "rules": DEFAULT_ATTENDANCE_RULES}]
        return Response(docs)

    def put(self, request):
        if not has_perm(request.user, "edit_attendance"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        scope = (request.data.get("scope") or "global").strip()
        scope_id = request.data.get("scope_id")
        rules = request.data.get("rules") or {}

        if scope == "global" and not is_super_admin(request.user):
            return Response({"detail": "Only Super Admin can edit global config."}, status=status.HTTP_403_FORBIDDEN)
        if scope == "branch" and not is_branch_allowed(request.user, int(scope_id)):
            return Response({"detail": "Branch not permitted."}, status=status.HTTP_403_FORBIDDEN)

        try:
            doc = upsert_attendance_config(scope, scope_id, rules, request.user.id)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        reevaluate_on_config_change_task(scope, str(scope_id) if scope_id is not None else None, days_back=1)
        return Response(doc)


class AdminLeavePolicyView(APIView):
    """GET/PUT /v1/admin/leave-config — global leave rate + effective-dated branch off-day allowances."""

    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not (has_perm(request.user, "view_leave") or has_perm(request.user, "view_attendance")):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        rate = LeavePolicySetting.get_monthly_rate()
        eff = parse_effective_month(request.query_params.get("effective_from"))

        allowed_bids = get_allowed_branches(request.user)
        branch_qs = Branch.objects.filter(is_active=True).order_by("name")
        if allowed_bids is not None:
            branch_qs = branch_qs.filter(id__in=allowed_bids)
        branches = list(branch_qs)

        rules_by_branch: dict[int, OffdayAllowanceRule] = {}
        if branches:
            rule_qs = (
                OffdayAllowanceRule.objects.filter(
                    branch_id__in=[b.id for b in branches],
                    effective_from__lte=eff,
                )
                .filter(Q(effective_to__isnull=True) | Q(effective_to__gt=eff))
                .order_by("branch_id", "-effective_from")
            )
            for r in rule_qs:
                if r.branch_id not in rules_by_branch:
                    rules_by_branch[r.branch_id] = r

        offday_allowances = [
            {
                "branch_id": b.id,
                "branch_name": b.name,
                "offday_special_allowance": float(rules_by_branch[b.id].offday_special_allowance)
                if b.id in rules_by_branch
                else None,
                "effective_from": rules_by_branch[b.id].effective_from.isoformat()
                if b.id in rules_by_branch
                else eff.isoformat(),
            }
            for b in branches
        ]

        return Response({
            "leave_granted_per_month": float(rate),
            "max_leave_cap": 45.0,
            "effective_from": eff.isoformat(),
            "offday_allowances": offday_allowances,
        })

    def put(self, request):
        if not (is_super_admin(request.user) or has_perm(request.user, "approve_leave")):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)

        if "branch_id" in request.data and "offday_special_allowance" in request.data:
            try:
                branch_id = int(request.data["branch_id"])
            except (TypeError, ValueError):
                return Response({"detail": "Valid branch_id is required."}, status=status.HTTP_400_BAD_REQUEST)
            if not is_branch_allowed(request.user, branch_id):
                return Response({"detail": "Branch not permitted."}, status=status.HTTP_403_FORBIDDEN)
            branch = Branch.objects.filter(id=branch_id, is_active=True).first()
            if not branch:
                return Response({"detail": "Branch not found."}, status=status.HTTP_404_NOT_FOUND)

            raw_amt = request.data.get("offday_special_allowance")
            try:
                amt = Decimal(str(raw_amt))
            except (InvalidOperation, TypeError, ValueError):
                return Response({"detail": "offday_special_allowance must be a valid number."}, status=status.HTTP_400_BAD_REQUEST)
            if amt < Decimal("0"):
                return Response({"detail": "offday_special_allowance cannot be negative."}, status=status.HTTP_400_BAD_REQUEST)

            eff = parse_effective_month(request.data.get("effective_from"))
            try:
                with transaction.atomic():
                    current = (
                        OffdayAllowanceRule.objects.select_for_update()
                        .filter(branch_id=branch_id, effective_from__lte=eff)
                        .filter(Q(effective_to__isnull=True) | Q(effective_to__gt=eff))
                        .order_by("-effective_from")
                        .first()
                    )
                    if current and current.effective_from == eff:
                        ensure_period_not_locked(current.effective_from, current.effective_to, branch_id=branch_id)
                        current.offday_special_allowance = amt.quantize(Decimal("0.01"))
                        current.updated_by = request.user
                        current.save(update_fields=["offday_special_allowance", "updated_by", "updated_at"])
                        saved = current
                    else:
                        nxt = (
                            OffdayAllowanceRule.objects.select_for_update()
                            .filter(branch_id=branch_id, effective_from__gt=eff)
                            .order_by("effective_from")
                            .first()
                        )
                        new_eff_to = current.effective_to if current else (nxt.effective_from if nxt else None)
                        ensure_period_not_locked(eff, new_eff_to, branch_id=branch_id)
                        if current:
                            current.effective_to = eff
                            current.save(update_fields=["effective_to", "updated_at"])
                        saved = OffdayAllowanceRule.objects.create(
                            branch=branch,
                            offday_special_allowance=amt.quantize(Decimal("0.01")),
                            effective_from=eff,
                            effective_to=new_eff_to,
                            updated_by=request.user,
                        )
            except ValueError as exc:
                return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)

            return Response({
                "branch_id": branch.id,
                "branch_name": branch.name,
                "offday_special_allowance": float(saved.offday_special_allowance),
                "effective_from": saved.effective_from.isoformat(),
            })

        raw_val = request.data.get("leave_granted_per_month")
        try:
            rate = Decimal(str(raw_val))
        except (InvalidOperation, TypeError, ValueError):
            return Response(
                {"detail": "leave_granted_per_month must be a valid number."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if rate < Decimal("0") or rate > Decimal("31"):
            return Response(
                {"detail": "leave_granted_per_month must be between 0 and 31."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        obj = LeavePolicySetting.objects.order_by("id").first()
        if obj is None:
            obj = LeavePolicySetting.objects.create(
                leave_granted_per_month=rate,
                updated_by=request.user,
            )
        else:
            obj.leave_granted_per_month = rate
            obj.updated_by = request.user
            obj.save(update_fields=["leave_granted_per_month", "updated_by", "updated_at"])
        return Response({"leave_granted_per_month": float(obj.leave_granted_per_month), "max_leave_cap": 45.0})
