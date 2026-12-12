from django.db import models


class AdminRole(models.TextChoices):
    SUPER_ADMIN = "super_admin", "Super Admin"
    ADMIN = "admin", "Admin"
    OPERATOR = "operator", "Operator"
    BRANCH_ADMIN = "branch_admin", "Branch Admin"
    BRANCH_OPERATOR = "branch_operator", "Branch Operator"
    VIEWER = "viewer", "Viewer"


class ScopeType(models.TextChoices):
    GLOBAL = "GLOBAL", "Global"
    BRANCH = "BRANCH", "Branch Scoped"
    CATEGORY = "CATEGORY", "Category Scoped"
    BRANCH_AND_CATEGORY = "BRANCH_AND_CATEGORY", "Branch & Category Scoped"


class Branch(models.Model):
    id = models.AutoField(primary_key=True)
    name = models.CharField(max_length=100, unique=True)
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "branches"
        ordering = ["name"]

    def __str__(self):
        return self.name


class Permission(models.Model):
    code = models.CharField(max_length=100, unique=True, db_index=True)
    resource = models.CharField(max_length=50, db_index=True)
    action = models.CharField(max_length=50, db_index=True)
    description = models.CharField(max_length=255, blank=True, default="")

    class Meta:
        db_table = "rbac_permissions"
        ordering = ["resource", "action"]

    def __str__(self):
        return self.code


class Role(models.Model):
    name = models.CharField(max_length=100, unique=True)
    slug = models.CharField(max_length=64, unique=True, db_index=True)
    description = models.CharField(max_length=255, blank=True, default="")
    scope_type = models.CharField(max_length=32, choices=ScopeType.choices, default=ScopeType.BRANCH)
    is_system = models.BooleanField(default=False)
    permissions = models.ManyToManyField(Permission, related_name="roles", blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "rbac_roles"
        ordering = ["name"]

    def __str__(self):
        return self.name


class AdminUser(models.Model):
    id = models.AutoField(primary_key=True)
    name = models.CharField(max_length=100)
    email = models.CharField(max_length=150, unique=True, db_index=True)
    mobile = models.CharField(max_length=20, null=True, blank=True)
    password_hash = models.CharField(max_length=255)
    role = models.CharField(max_length=50, default=AdminRole.ADMIN)
    custom_role = models.ForeignKey(
        Role,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="admins",
    )
    branch = models.ForeignKey(
        Branch,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="admins",
        db_column="branch_id",
        db_index=True,
    )
    allowed_branches = models.ManyToManyField(Branch, related_name="scoped_admins", blank=True)
    allowed_categories = models.ManyToManyField(
        "categories.RideCategory",
        related_name="scoped_admins",
        blank=True,
    )
    allowed_branch_ids = models.JSONField(null=True, blank=True)
    allowed_category_ids = models.JSONField(null=True, blank=True)
    permissions = models.JSONField(null=True, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)
    must_change_password = models.BooleanField(default=False)
    token_version = models.PositiveIntegerField(default=0)
    last_login_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_admins",
        db_column="created_by_id",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "admin_users"
        indexes = [
            models.Index(fields=["branch", "is_active"], name="idx_admin_branch_active"),
        ]

    @property
    def is_authenticated(self):
        return True

    def __str__(self):
        return f"{self.name} ({self.email})"
