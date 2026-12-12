from django.urls import path
from apps.audit import views

urlpatterns = [
    path("v1/admin/audit-logs", views.AdminAuditLogsView.as_view(), name="admin-audit-logs"),
]
