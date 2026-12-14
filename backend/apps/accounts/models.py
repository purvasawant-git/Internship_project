from django.conf import settings
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models


class UserType(models.TextChoices):
    ADMIN = "ADMIN", "Admin"
    DRIVER = "DRIVER", "Driver"


class Branch(models.Model):
    name = models.CharField(max_length=100, unique=True)
    state = models.CharField(max_length=100, blank=True, default="")
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        db_table = "branches"
        ordering = ["name"]

    def __str__(self):
        return self.name


class UserManager(BaseUserManager):
    def create_user(self, username: str, password: str | None = None, **extra_fields):
        if not username:
            raise ValueError("username is required")
        user = self.model(username=username, **extra_fields)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_superuser(self, username: str, password: str | None = None, **extra_fields):
        extra_fields.setdefault("user_type", UserType.ADMIN)
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)
        return self.create_user(username, password, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin):
    username = models.CharField(max_length=150, unique=True, db_index=True)
    email = models.EmailField(max_length=150, unique=True, null=True, blank=True)
    mobile = models.CharField(max_length=20, unique=True, null=True, blank=True)
    user_type = models.CharField(max_length=20, choices=UserType.choices, default=UserType.ADMIN, db_index=True)
    is_active = models.BooleanField(default=True, db_index=True)
    is_staff = models.BooleanField(default=False)
    must_change_password = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    USERNAME_FIELD = "username"
    REQUIRED_FIELDS = []

    objects = UserManager()

    class Meta:
        db_table = "accounts_user"

    def __str__(self):
        return self.username


class AdminProfile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="admin_profile")
    name = models.CharField(max_length=100)
    mobile = models.CharField(max_length=20, null=True, blank=True)
    branch = models.ForeignKey(
        Branch,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="admin_profiles",
        db_column="branch_id",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_admin_profiles",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "accounts_adminprofile"
        default_permissions = ()
        permissions = [
            ("manage_admins", "Can create, edit, and manage admins"),
            ("export_data", "Can export operational and master data"),
        ]

    def __str__(self):
        return f"{self.name} ({self.user.username})"


class AdminBranchScope(models.Model):
    admin_profile = models.ForeignKey(AdminProfile, on_delete=models.CASCADE, related_name="branch_scopes")
    branch = models.ForeignKey(Branch, on_delete=models.CASCADE, related_name="admin_scopes")

    class Meta:
        db_table = "accounts_adminbranchscope"
        constraints = [
            models.UniqueConstraint(fields=["admin_profile", "branch"], name="uq_admin_branch_scope"),
        ]


class AdminCategoryScope(models.Model):
    admin_profile = models.ForeignKey(AdminProfile, on_delete=models.CASCADE, related_name="category_scopes")
    ride_category = models.ForeignKey("categories.RideCategory", on_delete=models.CASCADE, related_name="admin_scopes")

    class Meta:
        db_table = "accounts_admincategoryscope"
        constraints = [
            models.UniqueConstraint(fields=["admin_profile", "ride_category"], name="uq_admin_category_scope"),
        ]
