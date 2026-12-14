from django.conf import settings
from django.db import models


class AuditLog(models.Model):
    admin = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="audit_logs",
        db_column="admin_id",
        db_index=True,
    )
    action = models.CharField(max_length=50, db_index=True)
    target_type = models.CharField(max_length=50, null=True, blank=True)
    target_id = models.BigIntegerField(null=True, blank=True)
    details = models.JSONField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = "audit_log"
        default_permissions = ()
        permissions = [
            ("view_audit_logs", "Can view security and master audit logs"),
        ]
        indexes = [
            models.Index(fields=["target_type", "target_id"], name="idx_audit_target"),
        ]
