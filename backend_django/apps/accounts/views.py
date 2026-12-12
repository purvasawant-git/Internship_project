import csv
from datetime import timedelta
from django.conf import settings
from django.core.validators import validate_email
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Q
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.authentication import AdminJWTAuthentication, invalidate_admin_cache
from apps.accounts.models import AdminRole, AdminUser, Branch, Permission, Role, ScopeType
from apps.accounts.ratelimit import check_login_lockout, clear_failed_logins, record_failed_login
from apps.accounts.rbac import (
    RBACPermission,
    can,
    ensure_default_roles,
    get_allowed_branches,
    is_branch_allowed,
)
from apps.accounts.security import create_access_token, generate_temp_password, hash_password, verify_password
from apps.audit.models import AuditLog


def _serialize_admin(admin: AdminUser) -> dict:
    m2m_branches = list(admin.allowed_branches.values_list("id", flat=True))
    m2m_categories = list(admin.allowed_categories.values_list("id", flat=True))
    return {
        "id": admin.id,
        "name": admin.name,
        "email": admin.email,
        "mobile": admin.mobile,
        "role": admin.role,
        "custom_role_id": admin.custom_role_id,
        "custom_role_slug": admin.custom_role.slug if admin.custom_role_id else None,
        "branch_id": admin.branch_id,
        "branch_name": admin.branch.name if admin.branch_id else None,
        "allowed_branch_ids": m2m_branches or admin.allowed_branch_ids or ([admin.branch_id] if admin.branch_id else []),
        "allowed_category_ids": m2m_categories or admin.allowed_category_ids or [],
        "permissions": admin.permissions or {},
        "is_active": admin.is_active,
        "must_change_password": admin.must_change_password,
        "last_login_at": admin.last_login_at.isoformat() if admin.last_login_at else None,
        "created_by_id": admin.created_by_id,
        "created_at": admin.created_at.isoformat() if admin.created_at else None,
    }


class AdminLoginView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        identifier = (request.data.get("email") or request.data.get("username") or "").strip().lower()
        password = (request.data.get("password") or "").strip()
        if not identifier or not password:
            return Response({"detail": "Email and password are required."}, status=status.HTTP_400_BAD_REQUEST)

        locked, _ = check_login_lockout("admin", identifier, max_attempts=10, lock_minutes=5)
        if locked:
            return Response({"detail": "Too many failed login attempts. Try again later."}, status=status.HTTP_429_TOO_MANY_REQUESTS)

        admin = (
            AdminUser.objects.select_related("branch", "custom_role")
            .prefetch_related("allowed_branches", "allowed_categories")
            .filter(Q(email__iexact=identifier) | Q(name__iexact=identifier), is_active=True)
            .first()
        )
        if not admin or not verify_password(password, admin.password_hash):
            record_failed_login("admin", identifier)
            return Response({"detail": "Invalid email or password."}, status=status.HTTP_401_UNAUTHORIZED)

        clear_failed_logins("admin", identifier)
        admin.last_login_at = timezone.now()
        admin.save(update_fields=["last_login_at"])

        token = create_access_token(
            {"sub": str(admin.id), "type": "admin", "role": admin.role},
            expires_delta=timedelta(hours=settings.ADMIN_TOKEN_HOURS),
            token_version=admin.token_version,
        )
        return Response({
            "access_token": token,
            "token_type": "bearer",
            "user": _serialize_admin(admin),
        })


class AdminMeView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        return Response(_serialize_admin(request.user))


class AdminChangePasswordView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def post(self, request):
        old_pw = (request.data.get("old_password") or "").strip()
        new_pw = (request.data.get("new_password") or "").strip()
        admin = request.user
        if not verify_password(old_pw, admin.password_hash):
            return Response({"detail": "Incorrect current password."}, status=status.HTTP_401_UNAUTHORIZED)
        if len(new_pw) < 8:
            return Response({"detail": "Password must be at least 8 characters."}, status=status.HTTP_400_BAD_REQUEST)
        admin.password_hash = hash_password(new_pw)
        admin.must_change_password = False
        admin.token_version += 1
        admin.save(update_fields=["password_hash", "must_change_password", "token_version"])
        invalidate_admin_cache(admin.id)
        return Response({"detail": "Password changed successfully."})


class BranchListCreateView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not can(request.user, "view", "branches") and not can(request.user, "view", "categories"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        qs = Branch.objects.all().order_by("name")
        allowed = get_allowed_branches(request.user)
        if allowed is not None:
            qs = qs.filter(id__in=allowed)
        return Response([
            {"id": b.id, "name": b.name, "is_active": b.is_active, "created_at": b.created_at.isoformat()}
            for b in qs
        ])

    def post(self, request):
        if not can(request.user, "create", "branches") and not can(request.user, "create", "categories"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        name = (request.data.get("name") or "").strip()
        if not name:
            return Response({"detail": "Branch name is required."}, status=status.HTTP_400_BAD_REQUEST)
        branch, created = Branch.objects.get_or_create(name__iexact=name, defaults={"name": name, "is_active": True})
        if not created and not branch.is_active:
            branch.is_active = True
            branch.save(update_fields=["is_active"])
        return Response(
            {"id": branch.id, "name": branch.name, "is_active": branch.is_active},
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class BranchDetailView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def put(self, request, branch_id: int):
        if not can(request.user, "edit", "branches", {"branch_id": branch_id}) and not can(request.user, "edit", "categories", {"branch_id": branch_id}):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        branch = Branch.objects.filter(id=branch_id).first()
        if not branch:
            return Response({"detail": "Branch not found."}, status=status.HTTP_404_NOT_FOUND)
        if "name" in request.data and request.data["name"]:
            branch.name = str(request.data["name"]).strip()
        if "is_active" in request.data:
            branch.is_active = bool(request.data["is_active"])
        branch.save()
        return Response({"id": branch.id, "name": branch.name, "is_active": branch.is_active})

    def delete(self, request, branch_id: int):
        if not can(request.user, "delete", "branches", {"branch_id": branch_id}) and not can(request.user, "delete", "categories", {"branch_id": branch_id}):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        branch = Branch.objects.filter(id=branch_id).first()
        if not branch:
            return Response({"detail": "Branch not found."}, status=status.HTTP_404_NOT_FOUND)
        branch.is_active = False
        branch.save(update_fields=["is_active"])
        return Response({"detail": "Branch deactivated."})


class RoleListCreateView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not can(request.user, "view", "roles") and not can(request.user, "view", "admins"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        ensure_default_roles()
        roles = Role.objects.prefetch_related("permissions").all()
        return Response([
            {
                "id": r.id,
                "name": r.name,
                "slug": r.slug,
                "description": r.description,
                "scope_type": r.scope_type,
                "is_system": r.is_system,
                "permissions": [p.code for p in r.permissions.all()],
            }
            for r in roles
        ])

    def post(self, request):
        if not can(request.user, "create", "roles"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        name = (request.data.get("name") or "").strip()
        slug = (request.data.get("slug") or name.lower().replace(" ", "_")).strip()
        if not name or not slug:
            return Response({"detail": "Role name and slug are required."}, status=status.HTTP_400_BAD_REQUEST)
        if Role.objects.filter(Q(slug=slug) | Q(name__iexact=name)).exists():
            return Response({"detail": "Role already exists."}, status=status.HTTP_409_CONFLICT)

        scope_type = request.data.get("scope_type", ScopeType.BRANCH)
        role = Role.objects.create(
            name=name,
            slug=slug,
            description=(request.data.get("description") or "").strip(),
            scope_type=scope_type,
            is_system=False,
        )
        perm_codes = request.data.get("permissions") or []
        if perm_codes:
            perms = Permission.objects.filter(code__in=perm_codes)
            role.permissions.set(perms)
        return Response({"id": role.id, "name": role.name, "slug": role.slug}, status=status.HTTP_201_CREATED)


class PermissionListView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not can(request.user, "view", "roles") and not can(request.user, "view", "admins"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        ensure_default_roles()
        return Response([
            {"id": p.id, "code": p.code, "resource": p.resource, "action": p.action, "description": p.description}
            for p in Permission.objects.all()
        ])


class AdminListCreateView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def _scoped_queryset(self, admin: AdminUser):
        qs = AdminUser.objects.select_related("branch", "custom_role").prefetch_related("allowed_branches", "allowed_categories")
        if admin.role != AdminRole.SUPER_ADMIN:
            qs = qs.exclude(role=AdminRole.SUPER_ADMIN)
            allowed = get_allowed_branches(admin)
            if allowed is not None:
                qs = qs.filter(Q(branch_id__in=allowed) | Q(allowed_branches__id__in=allowed)).distinct()
        return qs

    def get(self, request):
        if not can(request.user, "view", "admins"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        admins = self._scoped_queryset(request.user).order_by("-created_at")
        return Response([_serialize_admin(a) for a in admins])

    def post(self, request):
        if not can(request.user, "create", "admins"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        email = (request.data.get("email") or "").strip().lower()
        name = (request.data.get("name") or "").strip()
        password = (request.data.get("password") or "admin@autoriders").strip()
        if not email or not name:
            return Response({"detail": "Name and email are required."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            validate_email(email)
        except DjangoValidationError:
            return Response({"detail": "Invalid email address."}, status=status.HTTP_400_BAD_REQUEST)

        if AdminUser.objects.filter(email__iexact=email).exists():
            return Response({"detail": "Email already registered."}, status=status.HTTP_409_CONFLICT)

        role_val = (request.data.get("role") or AdminRole.OPERATOR).strip()
        if role_val == AdminRole.SUPER_ADMIN and request.user.role != AdminRole.SUPER_ADMIN:
            return Response({"detail": "Only Super Admin can assign super_admin."}, status=status.HTTP_403_FORBIDDEN)

        branch_id = request.data.get("branch_id")
        if branch_id and not is_branch_allowed(request.user, branch_id):
            return Response({"detail": "Branch not permitted."}, status=status.HTTP_403_FORBIDDEN)

        custom_role = None
        if request.data.get("custom_role_id"):
            custom_role = Role.objects.filter(id=request.data["custom_role_id"]).first()

        with transaction.atomic():
            new_admin = AdminUser.objects.create(
                name=name,
                email=email,
                mobile=request.data.get("mobile"),
                password_hash=hash_password(password),
                role=role_val,
                custom_role=custom_role,
                branch_id=branch_id,
                allowed_branch_ids=request.data.get("allowed_branch_ids") or [],
                allowed_category_ids=request.data.get("allowed_category_ids") or [],
                permissions=request.data.get("permissions") or {},
                must_change_password=True,
                created_by=request.user,
            )
            if request.data.get("allowed_branch_ids"):
                new_admin.allowed_branches.set(request.data["allowed_branch_ids"])
            if request.data.get("allowed_category_ids"):
                new_admin.allowed_categories.set(request.data["allowed_category_ids"])
            AuditLog.objects.create(
                admin=request.user,
                action="CREATE_ADMIN",
                target_type="admin_user",
                target_id=new_admin.id,
                details={"email": new_admin.email, "role": new_admin.role},
            )
        return Response(_serialize_admin(new_admin), status=status.HTTP_201_CREATED)


class AdminDetailView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request, admin_id: int):
        if not can(request.user, "view", "admins"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        target = AdminUser.objects.select_related("branch", "custom_role").filter(id=admin_id).first()
        if not target or (target.role == AdminRole.SUPER_ADMIN and request.user.role != AdminRole.SUPER_ADMIN):
            return Response({"detail": "Admin not found."}, status=status.HTTP_404_NOT_FOUND)
        data = _serialize_admin(target)
        logs = AuditLog.objects.filter(admin=target).order_by("-created_at")[:5]
        data["recent_logs"] = [
            {"id": l.id, "action": l.action, "created_at": l.created_at.isoformat()} for l in logs
        ]
        return Response(data)

    def patch(self, request, admin_id: int):
        if not can(request.user, "edit", "admins"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        target = AdminUser.objects.filter(id=admin_id).first()
        if not target:
            return Response({"detail": "Admin not found."}, status=status.HTTP_404_NOT_FOUND)
        if target.role == AdminRole.SUPER_ADMIN and request.user.role != AdminRole.SUPER_ADMIN:
            return Response({"detail": "Cannot modify Super Admin."}, status=status.HTTP_403_FORBIDDEN)

        for field in ("name", "mobile", "role", "branch_id", "permissions", "allowed_branch_ids", "allowed_category_ids"):
            if field in request.data:
                setattr(target, field, request.data[field])
        if "custom_role_id" in request.data:
            target.custom_role_id = request.data["custom_role_id"]
        target.token_version += 1
        target.save()
        if "allowed_branch_ids" in request.data and isinstance(request.data["allowed_branch_ids"], list):
            target.allowed_branches.set(request.data["allowed_branch_ids"])
        if "allowed_category_ids" in request.data and isinstance(request.data["allowed_category_ids"], list):
            target.allowed_categories.set(request.data["allowed_category_ids"])
        invalidate_admin_cache(target.id)
        return Response(_serialize_admin(target))


class AdminStatusActionView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]
    action_type = "deactivate"

    def post(self, request, admin_id: int):
        if not can(request.user, "edit", "admins"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        target = AdminUser.objects.filter(id=admin_id).first()
        if not target:
            return Response({"detail": "Admin not found."}, status=status.HTTP_404_NOT_FOUND)
        if target.id == request.user.id:
            return Response({"detail": "Cannot perform this action on your own account."}, status=status.HTTP_400_BAD_REQUEST)
        if target.role == AdminRole.SUPER_ADMIN and request.user.role != AdminRole.SUPER_ADMIN:
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        if request.user.role != AdminRole.SUPER_ADMIN:
            requester_branches = get_allowed_branches(request.user)
            if requester_branches is not None:
                target_branches = get_allowed_branches(target)
                if target_branches is None or not all(is_branch_allowed(request.user, bid) for bid in target_branches):
                    return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        temp_password = None
        if self.action_type == "deactivate":
            if target.role == AdminRole.SUPER_ADMIN:
                return Response({"detail": "Cannot deactivate active Super Admin directly."}, status=status.HTTP_400_BAD_REQUEST)
            target.is_active = False
            target.token_version += 1
        elif self.action_type == "activate":
            target.is_active = True
        elif self.action_type == "reset_password":
            temp_password = generate_temp_password()
            target.password_hash = hash_password(temp_password)
            target.must_change_password = True
            target.token_version += 1
        target.save()
        if self.action_type == "reset_password":
            AuditLog.objects.create(
                admin=request.user,
                action="RESET_ADMIN_PASSWORD",
                target_type="admin_user",
                target_id=target.id,
                details={"target_email": target.email, "target_role": target.role},
            )
        invalidate_admin_cache(target.id)
        payload = {"detail": f"Admin {self.action_type} completed."}
        if temp_password is not None:
            payload["temp_password"] = temp_password
        return Response(payload)


class TransferOwnershipView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def post(self, request):
        if request.user.role != AdminRole.SUPER_ADMIN:
            return Response({"detail": "Only Super Admin can transfer ownership."}, status=status.HTTP_403_FORBIDDEN)
        target_id = request.data.get("target_admin_id")
        if not target_id:
            return Response({"detail": "target_admin_id is required."}, status=status.HTTP_400_BAD_REQUEST)

        with transaction.atomic():
            current = AdminUser.objects.select_for_update().get(id=request.user.id)
            target = AdminUser.objects.select_for_update().filter(id=target_id, is_active=True).first()
            if not target or target.id == current.id:
                return Response({"detail": "Invalid active target admin."}, status=status.HTTP_400_BAD_REQUEST)
            target.role = AdminRole.SUPER_ADMIN
            target.token_version += 1
            target.save(update_fields=["role", "token_version"])

            current.role = AdminRole.ADMIN
            current.token_version += 1
            current.save(update_fields=["role", "token_version"])

        invalidate_admin_cache(current.id)
        invalidate_admin_cache(target.id)
        return Response({"detail": "Super Admin ownership transferred."})


class AdminExportView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not (can(request.user, "view", "admins") and can(request.user, "export", "admins")):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        qs = AdminUser.objects.select_related("branch").all()
        if request.user.role != AdminRole.SUPER_ADMIN:
            qs = qs.exclude(role=AdminRole.SUPER_ADMIN)
            allowed = get_allowed_branches(request.user)
            if allowed is not None:
                qs = qs.filter(Q(branch_id__in=allowed) | Q(allowed_branches__id__in=allowed)).distinct()
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="admins.csv"'
        writer = csv.writer(response)
        writer.writerow(["ID", "Name", "Email", "Role", "Branch", "Active"])
        for a in qs:
            writer.writerow([a.id, a.name, a.email, a.role, a.branch.name if a.branch_id else "", a.is_active])
        return response
