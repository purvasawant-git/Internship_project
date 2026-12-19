from decimal import Decimal, InvalidOperation
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.authentication import AdminJWTAuthentication
from apps.accounts.rbac import RBACPermission, has_perm, is_branch_allowed, is_super_admin
from apps.chauffeur_management.attendance.tasks import reevaluate_on_config_change_task
from apps.chauffeur_management.leave.models import LeavePolicySetting
from apps.core.mongo import DEFAULT_ATTENDANCE_RULES, get_mongo_db, upsert_attendance_config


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
    """GET/PUT /v1/admin/leave-config — single global monthly leave grant policy."""

    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not (has_perm(request.user, "view_leave") or has_perm(request.user, "view_attendance")):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        rate = LeavePolicySetting.get_monthly_rate()
        return Response({"leave_granted_per_month": float(rate), "max_leave_cap": 45.0})

    def put(self, request):
        if not (is_super_admin(request.user) or has_perm(request.user, "approve_leave")):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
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
