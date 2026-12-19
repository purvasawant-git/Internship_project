import csv
from django.contrib.auth.models import Group, Permission
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.db.models import Q
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenRefreshView

from apps.accounts.authentication import AdminJWTAuthentication, blacklist_refresh_token, blacklist_user_tokens
from apps.accounts.models import AdminBranchScope, AdminCategoryScope, AdminProfile, Branch, User, UserType
from apps.accounts.ratelimit import check_login_lockout, clear_failed_logins, record_failed_login
from apps.accounts.rbac import (
    ROLE_SLUGS,
    LoginRateThrottle,
    RBACPermission,
    get_allowed_branches,
    get_user_role,
    has_perm,
    is_branch_allowed,
    is_super_admin,
)
from apps.accounts.security import generate_temp_password
from apps.audit.models import AuditLog


def _serialize_admin(user: User) -> dict:
    profile = getattr(user, "admin_profile", None)
    role = get_user_role(user)
    branch_ids = list(AdminBranchScope.objects.filter(admin_profile=profile).values_list("branch_id", flat=True)) if profile else []
    category_ids = list(AdminCategoryScope.objects.filter(admin_profile=profile).values_list("ride_category_id", flat=True)) if profile else []
    if is_super_admin(user):
        perms = sorted(Permission.objects.values_list("codename", flat=True).distinct())
    else:
        perms = sorted(
            set(user.groups.values_list("permissions__codename", flat=True))
            | set(user.user_permissions.values_list("codename", flat=True))
        )
        perms = [p for p in perms if p]

    return {
        "id": user.id,
        "name": profile.name if profile else user.username,
        "email": user.email or user.username,
        "mobile": profile.mobile if profile else user.mobile,
        "role": role,
        "branch_id": profile.branch_id if profile else None,
        "branch_name": profile.branch.name if (profile and profile.branch_id) else None,
        "allowed_branch_ids": branch_ids,
        "allowed_category_ids": category_ids,
        "permissions": perms,
        "is_active": user.is_active,
        "must_change_password": user.must_change_password,
        "last_login": user.last_login.isoformat() if user.last_login else None,
        "created_by_id": profile.created_by_id if profile else None,
        "created_at": user.created_at.isoformat() if user.created_at else None,
    }


def _sync_scopes(profile: AdminProfile, branch_ids: list[int] | None, category_ids: list[int] | None) -> None:
    if branch_ids is not None:
        AdminBranchScope.objects.filter(admin_profile=profile).delete()
        AdminBranchScope.objects.bulk_create([
            AdminBranchScope(admin_profile=profile, branch_id=int(bid))
            for bid in dict.fromkeys(branch_ids)
        ])
    if category_ids is not None:
        AdminCategoryScope.objects.filter(admin_profile=profile).delete()
        AdminCategoryScope.objects.bulk_create([
            AdminCategoryScope(admin_profile=profile, ride_category_id=int(cid))
            for cid in dict.fromkeys(category_ids)
        ])


class AdminLoginView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [LoginRateThrottle]

    def post(self, request):
        identifier = (request.data.get("email") or request.data.get("username") or "").strip().lower()
        password = (request.data.get("password") or "").strip()
        if not identifier or not password:
            return Response({"detail": "Email and password are required."}, status=status.HTTP_400_BAD_REQUEST)

        locked, _ = check_login_lockout("admin", identifier, max_attempts=10, lock_minutes=5)
        if locked:
            return Response({"detail": "Too many failed login attempts. Try again later."}, status=status.HTTP_429_TOO_MANY_REQUESTS)

        user = (
            User.objects.select_related("admin_profile", "admin_profile__branch")
            .prefetch_related("groups")
            .filter(Q(username__iexact=identifier) | Q(email__iexact=identifier), user_type=UserType.ADMIN, is_active=True)
            .first()
        )
        if not user or not user.check_password(password):
            record_failed_login("admin", identifier)
            AuditLog.objects.create(action="login_failed", target_type="user", details={"identifier": identifier})
            return Response({"detail": "Invalid email or password."}, status=status.HTTP_401_UNAUTHORIZED)

        clear_failed_logins("admin", identifier)
        user.last_login = timezone.now()
        user.save(update_fields=["last_login"])

        refresh = RefreshToken.for_user(user)
        refresh["user_type"] = UserType.ADMIN
        AuditLog.objects.create(admin=user, action="login_success", target_type="user", target_id=user.id)

        return Response({
            "access_token": str(refresh.access_token),
            "refresh_token": str(refresh),
            "token_type": "bearer",
            "user": _serialize_admin(user),
        })


class AdminRefreshView(TokenRefreshView):
    authentication_classes = []
    permission_classes = [AllowAny]


class AdminLogoutView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def post(self, request):
        raw_refresh = (request.data.get("refresh_token") or request.data.get("refresh") or "").strip()
        if raw_refresh:
            blacklist_refresh_token(raw_refresh)
        AuditLog.objects.create(admin=request.user, action="token_revoked", target_type="user", target_id=request.user.id)
        return Response({"detail": "Logged out."})


class AdminLogoutAllView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def post(self, request):
        revoked = blacklist_user_tokens(request.user)
        AuditLog.objects.create(
            admin=request.user,
            action="token_revoked",
            target_type="user",
            target_id=request.user.id,
            details={"scope": "all_devices", "count": revoked},
        )
        return Response({"detail": "Logged out from all devices.", "revoked_tokens": revoked})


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
        user = request.user
        if not user.check_password(old_pw):
            return Response({"detail": "Incorrect current password."}, status=status.HTTP_401_UNAUTHORIZED)
        if len(new_pw) < 8:
            return Response({"detail": "Password must be at least 8 characters."}, status=status.HTTP_400_BAD_REQUEST)
        user.set_password(new_pw)
        user.must_change_password = False
        user.save(update_fields=["password", "must_change_password"])
        blacklist_user_tokens(user)
        AuditLog.objects.create(admin=user, action="password_changed", target_type="user", target_id=user.id)
        return Response({"detail": "Password changed successfully."})


class BranchListCreateView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not has_perm(request.user, "view_categories"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        qs = Branch.objects.all().order_by("name")
        is_active_param = request.query_params.get("is_active")
        if is_active_param is not None:
            qs = qs.filter(is_active=is_active_param.lower() == "true")
        allowed = get_allowed_branches(request.user)
        if allowed is not None:
            qs = qs.filter(id__in=allowed)
        return Response([
            {"id": b.id, "name": b.name, "state": b.state, "is_active": b.is_active}
            for b in qs
        ])

    def post(self, request):
        if not has_perm(request.user, "edit_categories"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        name = (request.data.get("name") or "").strip().upper()
        state = (request.data.get("state") or "").strip()
        if not name:
            return Response({"detail": "Branch name is required."}, status=status.HTTP_400_BAD_REQUEST)
        if Branch.objects.filter(name__iexact=name).exists():
            return Response({"detail": f"Branch '{name}' already exists."}, status=status.HTTP_400_BAD_REQUEST)
        branch = Branch.objects.create(name=name, state=state, is_active=True)
        return Response(
            {"id": branch.id, "name": branch.name, "state": branch.state, "is_active": branch.is_active},
            status=status.HTTP_201_CREATED,
        )


class BranchDetailView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def put(self, request, branch_id: int):
        if not has_perm(request.user, "edit_categories", {"branch_id": branch_id}):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        branch = Branch.objects.filter(id=branch_id).first()
        if not branch:
            return Response({"detail": "Branch not found."}, status=status.HTTP_404_NOT_FOUND)
        restored_categories = 0
        restored_drivers = 0
        with transaction.atomic():
            if "name" in request.data and str(request.data["name"]).strip():
                branch.name = str(request.data["name"]).strip().upper()
            if "state" in request.data:
                branch.state = str(request.data["state"] or "").strip()
            if "is_active" in request.data:
                new_active = bool(request.data["is_active"])
                was_active = branch.is_active
                branch.is_active = new_active
                from apps.categories.models import RideCategory
                from apps.drivers.models import Driver
                if not new_active and was_active:
                    RideCategory.objects.filter(branch=branch, is_active=True).update(
                        is_active=False, deactivated_by_branch=True
                    )
                    drv_qs = Driver.objects.select_related("user").filter(branch=branch, is_active=True)
                    user_ids = list(drv_qs.values_list("user_id", flat=True))
                    drv_qs.update(is_active=False, deactivated_by_branch=True)
                    if user_ids:
                        User.objects.filter(id__in=user_ids).update(is_active=False)
                        for u in User.objects.filter(id__in=user_ids):
                            blacklist_user_tokens(u)
                    AuditLog.objects.create(
                        admin=request.user,
                        action="branch_deactivated",
                        target_type="branch",
                        target_id=branch.id,
                        details={"name": branch.name},
                    )
                elif new_active and not was_active:
                    restored_categories = RideCategory.objects.filter(
                        branch=branch, deactivated_by_branch=True
                    ).update(is_active=True, deactivated_by_branch=False)
                    drv_qs = Driver.objects.filter(branch=branch, deactivated_by_branch=True)
                    user_ids = list(drv_qs.values_list("user_id", flat=True))
                    restored_drivers = drv_qs.update(is_active=True, deactivated_by_branch=False)
                    if user_ids:
                        User.objects.filter(id__in=user_ids).update(is_active=True)
                    AuditLog.objects.create(
                        admin=request.user,
                        action="branch_activated",
                        target_type="branch",
                        target_id=branch.id,
                        details={
                            "name": branch.name,
                            "restored_categories": restored_categories,
                            "restored_drivers": restored_drivers,
                        },
                    )
            branch.save()
        return Response({
            "id": branch.id,
            "name": branch.name,
            "state": branch.state,
            "is_active": branch.is_active,
            "restored_categories": restored_categories,
            "restored_drivers": restored_drivers,
        })


class RoleListView(APIView):
    """Read-only endpoint exposing the 5 code-managed RBAC Groups (PUT/PATCH/DELETE blocked)."""
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not has_perm(request.user, "manage_admins"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        groups = Group.objects.prefetch_related("permissions").filter(name__in=ROLE_SLUGS).order_by("name")
        return Response([
            {
                "id": g.id,
                "name": g.name,
                "is_locked": g.name == "super_admin",
                "permissions": sorted(g.permissions.values_list("codename", flat=True)),
            }
            for g in groups
        ])


class PermissionListView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not has_perm(request.user, "manage_admins"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        perms = Permission.objects.select_related("content_type").order_by("codename")
        return Response([
            {"id": p.id, "codename": p.codename, "name": p.name, "app": p.content_type.app_label}
            for p in perms
        ])


class AdminListCreateView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not has_perm(request.user, "manage_admins"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        qs = User.objects.select_related("admin_profile", "admin_profile__branch").prefetch_related("groups").filter(user_type=UserType.ADMIN).order_by("-created_at")
        allowed = get_allowed_branches(request.user)
        if allowed is not None:
            qs = qs.filter(
                Q(admin_profile__branch_id__in=allowed) | Q(admin_profile__branch_scopes__branch_id__in=allowed)
            ).distinct()
        search = (request.query_params.get("search") or "").strip()
        if search:
            qs = qs.filter(
                Q(admin_profile__name__icontains=search) | Q(email__icontains=search) | Q(username__icontains=search)
            )
        if request.query_params.get("is_active") is not None:
            qs = qs.filter(is_active=request.query_params.get("is_active").lower() == "true")
        branch_id = request.query_params.get("branch_id")
        if branch_id:
            try:
                bid = int(branch_id)
                qs = qs.filter(
                    Q(admin_profile__branch_id=bid) | Q(admin_profile__branch_scopes__branch_id=bid)
                ).distinct()
            except ValueError:
                return Response({"detail": "Invalid branch_id."}, status=status.HTTP_400_BAD_REQUEST)
        return Response([_serialize_admin(u) for u in qs])

    def post(self, request):
        if not has_perm(request.user, "manage_admins"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        name = (request.data.get("name") or "").strip()
        email = (request.data.get("email") or "").strip().lower()
        role_name = (request.data.get("role") or "branch_admin").strip()
        if not name or not email:
            return Response({"detail": "name and email are required."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            validate_email(email)
        except DjangoValidationError:
            return Response({"detail": "Invalid email address."}, status=status.HTTP_400_BAD_REQUEST)
        allowed_domains = ("@autorider.in", "@autoriders.in", "@rentcarindia.com")
        if not email.endswith(allowed_domains):
            return Response({"detail": "Email must belong to @autorider.in, @autoriders.in, or @rentcarindia.com."}, status=status.HTTP_400_BAD_REQUEST)
        if role_name not in ROLE_SLUGS:
            return Response({"detail": f"Invalid role. Must be one of {ROLE_SLUGS}."}, status=status.HTTP_400_BAD_REQUEST)
        if role_name == "super_admin" and not is_super_admin(request.user):
            return Response({"detail": "Only super_admin can assign super_admin."}, status=status.HTTP_403_FORBIDDEN)
        if User.objects.filter(Q(username__iexact=email) | Q(email__iexact=email)).exists():
            return Response({"detail": "Admin with this email already exists."}, status=status.HTTP_409_CONFLICT)

        branch_id = request.data.get("branch_id")
        allowed_branch_ids = request.data.get("allowed_branch_ids")
        allowed_category_ids = request.data.get("allowed_category_ids")
        if role_name == "branch_admin" and not branch_id and not (isinstance(allowed_branch_ids, list) and len(allowed_branch_ids) > 0):
            return Response({"detail": "branch_admin requires a branch_id or allowed_branch_ids."}, status=status.HTTP_400_BAD_REQUEST)

        if branch_id and not is_branch_allowed(request.user, int(branch_id)):
            return Response({"detail": "Branch not permitted."}, status=status.HTTP_403_FORBIDDEN)
        if isinstance(allowed_branch_ids, list):
            for bid in allowed_branch_ids:
                if not is_branch_allowed(request.user, int(bid)):
                    return Response({"detail": f"Branch {bid} not permitted."}, status=status.HTTP_403_FORBIDDEN)

        raw_pw = (request.data.get("password") or "").strip()
        if raw_pw and len(raw_pw) < 8:
            return Response({"detail": "Password must be at least 8 characters."}, status=status.HTTP_400_BAD_REQUEST)
        raw_pw = raw_pw or generate_temp_password()
        with transaction.atomic():
            user = User.objects.create_user(
                username=email,
                email=email,
                password=raw_pw,
                user_type=UserType.ADMIN,
                is_active=True,
                must_change_password=True,
            )
            grp = Group.objects.get(name=role_name)
            user.groups.add(grp)
            profile = AdminProfile.objects.create(
                user=user,
                name=name,
                mobile=(request.data.get("mobile") or "").strip() or None,
                branch_id=int(branch_id) if branch_id else None,
                created_by=request.user,
            )
            _sync_scopes(
                profile,
                allowed_branch_ids if isinstance(allowed_branch_ids, list) else ([int(branch_id)] if branch_id else []),
                allowed_category_ids if isinstance(allowed_category_ids, list) else [],
            )
            AuditLog.objects.create(
                admin=request.user,
                action="admin_created",
                target_type="user",
                target_id=user.id,
                details={"email": email, "role": role_name},
            )
        return Response({"user": _serialize_admin(user), "temp_password": raw_pw}, status=status.HTTP_201_CREATED)


class AdminDetailView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request, admin_id: int):
        if not has_perm(request.user, "manage_admins"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        target = User.objects.select_related("admin_profile", "admin_profile__branch").prefetch_related("groups").filter(id=admin_id, user_type=UserType.ADMIN).first()
        if not target:
            return Response({"detail": "Admin not found."}, status=status.HTTP_404_NOT_FOUND)
        data = _serialize_admin(target)
        logs = AuditLog.objects.filter(Q(admin=target) | Q(target_type="user", target_id=target.id)).order_by("-created_at")[:10]
        data["recent_logs"] = [
            {
                "id": l.id,
                "action": l.action,
                "target_type": l.target_type,
                "target_id": l.target_id,
                "details": l.details,
                "created_at": l.created_at.isoformat() if l.created_at else None,
            }
            for l in logs
        ]
        return Response(data)

    def patch(self, request, admin_id: int):
        if not has_perm(request.user, "manage_admins"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        target = User.objects.select_related("admin_profile").filter(id=admin_id, user_type=UserType.ADMIN).first()
        if not target or not hasattr(target, "admin_profile"):
            return Response({"detail": "Admin not found."}, status=status.HTTP_404_NOT_FOUND)

        if is_super_admin(target) and not is_super_admin(request.user):
            return Response({"detail": "Cannot modify super_admin."}, status=status.HTTP_403_FORBIDDEN)

        profile = target.admin_profile
        if not is_super_admin(request.user) and profile.branch_id and not is_branch_allowed(request.user, profile.branch_id):
            return Response({"detail": "Branch not permitted."}, status=status.HTTP_403_FORBIDDEN)

        with transaction.atomic():
            if "name" in request.data and str(request.data["name"]).strip():
                profile.name = str(request.data["name"]).strip()
            if "mobile" in request.data:
                profile.mobile = (request.data["mobile"] or "").strip() or None
            if "branch_id" in request.data:
                bid = request.data["branch_id"]
                if bid and not is_branch_allowed(request.user, int(bid)):
                    return Response({"detail": "Branch not permitted."}, status=status.HTTP_403_FORBIDDEN)
                profile.branch_id = int(bid) if bid else None
            profile.save()

            if "role" in request.data:
                new_role = str(request.data["role"]).strip()
                if new_role not in ROLE_SLUGS:
                    return Response({"detail": "Invalid role."}, status=status.HTTP_400_BAD_REQUEST)
                old_role = get_user_role(target)
                if new_role != old_role:
                    if new_role == "super_admin" or old_role == "super_admin":
                        if not is_super_admin(request.user):
                            return Response({"detail": "Only super_admin can grant or remove super_admin."}, status=status.HTTP_403_FORBIDDEN)
                        if target.id == request.user.id:
                            return Response({"detail": "Cannot demote yourself; use Transfer Ownership."}, status=status.HTTP_400_BAD_REQUEST)
                    target.groups.clear()
                    target.groups.add(Group.objects.get(name=new_role))
                    AuditLog.objects.create(
                        admin=request.user,
                        action="role_changed",
                        target_type="user",
                        target_id=target.id,
                        details={"old_role": old_role, "new_role": new_role},
                    )

            branch_ids = request.data.get("allowed_branch_ids") if isinstance(request.data.get("allowed_branch_ids"), list) else None
            cat_ids = request.data.get("allowed_category_ids") if isinstance(request.data.get("allowed_category_ids"), list) else None
            if branch_ids is not None or cat_ids is not None:
                _sync_scopes(profile, branch_ids, cat_ids)
                AuditLog.objects.create(
                    admin=request.user,
                    action="scope_changed",
                    target_type="user",
                    target_id=target.id,
                    details={"branch_ids": branch_ids, "category_ids": cat_ids},
                )
        return Response(_serialize_admin(target))


class AdminStatusActionView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]
    action_type = "deactivate"

    def post(self, request, admin_id: int):
        if not has_perm(request.user, "manage_admins"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        target = User.objects.select_related("admin_profile").filter(id=admin_id, user_type=UserType.ADMIN).first()
        if not target:
            return Response({"detail": "Admin not found."}, status=status.HTTP_404_NOT_FOUND)
        if target.id == request.user.id and self.action_type == "deactivate":
            return Response({"detail": "Cannot deactivate yourself."}, status=status.HTTP_400_BAD_REQUEST)
        if is_super_admin(target) and self.action_type == "deactivate":
            active_sa_count = User.objects.filter(groups__name="super_admin", is_active=True).exclude(id=target.id).count()
            if active_sa_count == 0:
                return Response({"detail": "Cannot deactivate the last super_admin."}, status=status.HTTP_400_BAD_REQUEST)

        if self.action_type == "deactivate":
            target.is_active = False
            target.save(update_fields=["is_active"])
            blacklist_user_tokens(target)
            AuditLog.objects.create(admin=request.user, action="admin_deactivated", target_type="user", target_id=target.id)
            return Response({"detail": "Admin deactivated."})

        if self.action_type == "activate":
            target.is_active = True
            target.must_change_password = True
            target.save(update_fields=["is_active", "must_change_password"])
            AuditLog.objects.create(admin=request.user, action="admin_reactivated", target_type="user", target_id=target.id)
            return Response({"detail": "Admin activated (password reset required on next login)."})

        temp_pw = generate_temp_password()
        target.set_password(temp_pw)
        target.must_change_password = True
        target.save(update_fields=["password", "must_change_password"])
        blacklist_user_tokens(target)
        AuditLog.objects.create(admin=request.user, action="admin_password_reset", target_type="user", target_id=target.id)
        return Response({"temp_password": temp_pw})


class AdminExportView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not has_perm(request.user, "export_data"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        qs = User.objects.select_related("admin_profile", "admin_profile__branch").prefetch_related("groups").filter(user_type=UserType.ADMIN)
        allowed = get_allowed_branches(request.user)
        if allowed is not None:
            qs = qs.filter(admin_profile__branch_id__in=allowed)
        resp = HttpResponse(content_type="text/csv")
        resp["Content-Disposition"] = 'attachment; filename="admins.csv"'
        writer = csv.writer(resp)
        writer.writerow(["ID", "Name", "Email", "Role", "Branch", "Active"])
        for u in qs:
            p = getattr(u, "admin_profile", None)
            writer.writerow([u.id, p.name if p else "", u.email or u.username, get_user_role(u), p.branch.name if (p and p.branch_id) else "", u.is_active])
        return resp


class TransferOwnershipView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def post(self, request):
        if not is_super_admin(request.user):
            return Response({"detail": "Only super_admin can transfer ownership."}, status=status.HTTP_403_FORBIDDEN)
        password = (request.data.get("password") or "").strip()
        target_id = request.data.get("target_admin_id")
        if not password or not request.user.check_password(password):
            return Response({"detail": "Invalid password confirmation."}, status=status.HTTP_401_UNAUTHORIZED)
        target = User.objects.filter(id=target_id, user_type=UserType.ADMIN, is_active=True).first()
        if not target or target.id == request.user.id:
            return Response({"detail": "Valid active target admin is required."}, status=status.HTTP_400_BAD_REQUEST)

        sa_group = Group.objects.get(name="super_admin")
        ba_group = Group.objects.get(name="branch_admin")

        with transaction.atomic():
            # 1. Promote target first so there are never zero super_admins
            target.groups.clear()
            target.groups.add(sa_group)
            # 2. Demote caller
            request.user.groups.clear()
            request.user.groups.add(ba_group)
            # 3. Blacklist caller's refresh tokens so they sign in fresh with new role
            blacklist_user_tokens(request.user)
            AuditLog.objects.create(
                admin=request.user,
                action="ownership_transferred",
                target_type="user",
                target_id=target.id,
                details={"from_user_id": request.user.id, "to_user_id": target.id},
            )
        return Response({"detail": "Ownership transferred."})
