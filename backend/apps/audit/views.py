from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.authentication import AdminJWTAuthentication
from apps.accounts.rbac import RBACPermission, has_perm
from apps.audit.models import AuditLog


class AdminAuditLogsView(APIView):
    """GET /v1/admin/audit-logs — SQL-paginated security & master audit log."""
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not has_perm(request.user, "view_audit_logs"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        qs = AuditLog.objects.select_related("admin", "admin__admin_profile").order_by("-created_at")
        action = request.query_params.get("action")
        if action:
            qs = qs.filter(action=action)
        page = max(1, int(request.query_params.get("page", 1)))
        limit = min(200, max(1, int(request.query_params.get("limit", 50))))
        total = qs.count()
        items = []
        for l in qs[(page - 1) * limit : page * limit]:
            prof = getattr(l.admin, "admin_profile", None) if l.admin_id else None
            items.append({
                "id": l.id,
                "admin_id": l.admin_id,
                "admin_name": prof.name if prof else (l.admin.username if l.admin_id else None),
                "action": l.action,
                "target_type": l.target_type,
                "target_id": l.target_id,
                "details": l.details,
                "created_at": l.created_at.isoformat(),
            })
        return Response({"total": total, "page": page, "limit": limit, "items": items})
