from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.authentication import AdminJWTAuthentication
from apps.accounts.rbac import RBACPermission, can
from apps.audit.models import AuditLog


class AdminAuditLogsView(APIView):
    """GET /v1/admin/audit-logs — SQL-paginated (never loads full table into RAM)."""
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not can(request.user, "view", "audit_logs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        qs = AuditLog.objects.select_related("admin").order_by("-created_at")
        action = request.query_params.get("action")
        if action:
            qs = qs.filter(action=action)
        page = max(1, int(request.query_params.get("page", 1)))
        limit = min(200, max(1, int(request.query_params.get("limit", 50))))
        total = qs.count()
        items = [
            {
                "id": l.id,
                "admin_id": l.admin_id,
                "admin_name": l.admin.name if l.admin_id else None,
                "action": l.action,
                "target_type": l.target_type,
                "target_id": l.target_id,
                "details": l.details,
                "created_at": l.created_at.isoformat(),
            }
            for l in qs[(page - 1) * limit : page * limit]
        ]
        return Response({"total": total, "page": page, "limit": limit, "items": items})
