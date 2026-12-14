from datetime import date
from django.db import transaction
from django.db.models import Q
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.authentication import AdminJWTAuthentication, blacklist_user_tokens
from apps.accounts.models import User, UserType
from apps.accounts.rbac import RBACPermission, get_allowed_branches, get_allowed_categories, has_perm, is_branch_allowed
from apps.accounts.security import generate_temp_password
from apps.audit.models import AuditLog
from apps.core.crypto import decrypt_sensitive_field, encrypt_sensitive_field
from apps.drivers.models import Driver, EmployeeProfile, EmploymentType


def _parse_iso_date(val) -> tuple[date | None, str | None]:
    if not val:
        return None, None
    try:
        return date.fromisoformat(str(val).strip()[:10]), None
    except ValueError:
        return None, f"Invalid date format '{val}'. Expected YYYY-MM-DD."


def _safe_decrypt(val: str | None) -> str | None:
    if not val:
        return val
    try:
        return decrypt_sensitive_field(val)
    except ValueError:
        return None


def serialize_driver(d: Driver, include_sensitive: bool = False) -> dict:
    prof = getattr(d, "sensitive_profile", None)
    data = {
        "id": d.id,
        "name": d.name,
        "mobile": d.mobile,
        "branch_id": d.branch_id,
        "branch_name": d.branch.name if d.branch_id else None,
        "ride_category_id": d.ride_category_id,
        "ride_category": d.ride_category.name if d.ride_category_id else None,
        "source_company": d.source_company,
        "employment_type": d.employment_type,
        "reporting_from": d.reporting_from,
        "reporting_to": d.reporting_to,
        "custom_reporting_from": d.custom_reporting_from,
        "custom_reporting_to": d.custom_reporting_to,
        "working_hours_display": d.working_hours_display,
        "is_active": d.is_active,
        "must_change_password": d.user.must_change_password if d.user_id else False,
        "created_at": d.created_at.isoformat() if d.created_at else None,
    }
    if include_sensitive and prof:
        data.update({
            "dob": prof.dob.isoformat() if prof.dob else None,
            "doj": prof.doj.isoformat() if prof.doj else None,
            "leaving_date": prof.leaving_date.isoformat() if prof.leaving_date else None,
            "gender": prof.gender,
            "is_disabled": prof.is_disabled,
            "esic_is_eligible": prof.esic_is_eligible,
            "esic_active_until": prof.esic_active_until,
            "dl_number": prof.dl_number,
            "dl_expiry": prof.dl_expiry.isoformat() if prof.dl_expiry else None,
            "pan_number": _safe_decrypt(prof.pan_number_enc),
            "bank_name": prof.bank_name,
            "bank_account_no": _safe_decrypt(prof.bank_account_no_enc),
            "bank_ifsc": prof.bank_ifsc,
            "pf_number": _safe_decrypt(prof.pf_number_enc),
        })
    return data


def _upsert_sensitive_profile(driver: Driver, data: dict) -> str | None:
    prof, _ = EmployeeProfile.objects.get_or_create(driver=driver)
    for df in ("dob", "doj", "leaving_date", "dl_expiry"):
        if df in data:
            parsed, err = _parse_iso_date(data[df])
            if err:
                return err
            setattr(prof, df, parsed)
    for plain in ("gender", "dl_number", "bank_name", "bank_ifsc"):
        if plain in data:
            setattr(prof, plain, data[plain])
    for bf in ("is_disabled", "esic_is_eligible"):
        if bf in data:
            setattr(prof, bf, bool(data[bf]))
    if "esic_active_until" in data:
        prof.esic_active_until = int(data["esic_active_until"]) if data["esic_active_until"] else None
    if "pan_number" in data:
        prof.pan_number_enc = encrypt_sensitive_field(data["pan_number"])
    if "bank_account_no" in data:
        prof.bank_account_no_enc = encrypt_sensitive_field(data["bank_account_no"])
    if "pf_number" in data:
        prof.pf_number_enc = encrypt_sensitive_field(data["pf_number"])
    prof.save()
    return None


class AdminDriverListCreateView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def _scoped_qs(self, admin):
        qs = Driver.objects.select_related("user", "branch", "ride_category", "sensitive_profile").order_by("name")
        allowed_branches = get_allowed_branches(admin)
        if allowed_branches is not None:
            qs = qs.filter(branch_id__in=allowed_branches)
        allowed_cats = get_allowed_categories(admin)
        if allowed_cats is not None:
            qs = qs.filter(ride_category_id__in=allowed_cats)
        return qs

    def get(self, request):
        if not has_perm(request.user, "view_drivers"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        qs = self._scoped_qs(request.user)
        search = (request.query_params.get("search") or "").strip()
        if search:
            qs = qs.filter(Q(name__icontains=search) | Q(mobile__icontains=search))
        branch_id = request.query_params.get("branch_id")
        if branch_id:
            qs = qs.filter(branch_id=branch_id)
        if request.query_params.get("is_active") is not None:
            qs = qs.filter(is_active=request.query_params.get("is_active").lower() == "true")
        include_sensitive = has_perm(request.user, "view_sensitive_profile")
        return Response([serialize_driver(d, include_sensitive=include_sensitive) for d in qs])

    def post(self, request):
        if not has_perm(request.user, "edit_drivers"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        name = (request.data.get("name") or "").strip()
        mobile = (request.data.get("mobile") or "").strip()
        if not name or not mobile:
            return Response({"detail": "name and mobile are required."}, status=status.HTTP_400_BAD_REQUEST)
        branch_id = request.data.get("branch_id")
        if branch_id and not is_branch_allowed(request.user, int(branch_id)):
            return Response({"detail": "Branch not permitted."}, status=status.HTTP_403_FORBIDDEN)
        if Driver.objects.filter(mobile=mobile).exists() or User.objects.filter(username=mobile).exists():
            return Response({"detail": "Driver with this mobile already exists."}, status=status.HTTP_409_CONFLICT)

        raw_pw = (request.data.get("password") or "").strip() or generate_temp_password()
        with transaction.atomic():
            user = User.objects.create_user(
                username=mobile,
                mobile=mobile,
                password=raw_pw,
                user_type=UserType.DRIVER,
                is_active=True,
                must_change_password=True,
            )
            driver = Driver.objects.create(
                user=user,
                name=name,
                mobile=mobile,
                branch_id=int(branch_id) if branch_id else None,
                ride_category_id=request.data.get("ride_category_id"),
                source_company=request.data.get("source_company"),
                employment_type=request.data.get("employment_type") or EmploymentType.REGULAR,
                custom_reporting_from=request.data.get("custom_reporting_from"),
                custom_reporting_to=request.data.get("custom_reporting_to"),
            )
            if has_perm(request.user, "view_sensitive_profile"):
                err = _upsert_sensitive_profile(driver, request.data)
                if err:
                    raise ValueError(err)
        return Response({"driver": serialize_driver(driver, include_sensitive=has_perm(request.user, "view_sensitive_profile")), "temp_password": raw_pw}, status=status.HTTP_201_CREATED)


class AdminDriverDetailView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request, driver_id: int):
        if not has_perm(request.user, "view_drivers"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        driver = Driver.objects.select_related("user", "branch", "ride_category", "sensitive_profile").filter(id=driver_id).first()
        if not driver or not is_branch_allowed(request.user, driver.branch_id):
            return Response({"detail": "Driver not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(serialize_driver(driver, include_sensitive=has_perm(request.user, "view_sensitive_profile")))

    def patch(self, request, driver_id: int):
        if not has_perm(request.user, "edit_drivers"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        driver = Driver.objects.select_related("user", "sensitive_profile").filter(id=driver_id).first()
        if not driver or not is_branch_allowed(request.user, driver.branch_id):
            return Response({"detail": "Driver not found."}, status=status.HTTP_404_NOT_FOUND)

        with transaction.atomic():
            for f in ("name", "source_company", "employment_type", "custom_reporting_from", "custom_reporting_to"):
                if f in request.data:
                    setattr(driver, f, request.data[f])
            if "branch_id" in request.data:
                bid = request.data["branch_id"]
                if bid and not is_branch_allowed(request.user, int(bid)):
                    return Response({"detail": "Branch not permitted."}, status=status.HTTP_403_FORBIDDEN)
                driver.branch_id = int(bid) if bid else None
            if "ride_category_id" in request.data:
                driver.ride_category_id = request.data["ride_category_id"]
            driver.save()

            if has_perm(request.user, "view_sensitive_profile"):
                err = _upsert_sensitive_profile(driver, request.data)
                if err:
                    return Response({"detail": err}, status=status.HTTP_400_BAD_REQUEST)
        return Response(serialize_driver(driver, include_sensitive=has_perm(request.user, "view_sensitive_profile")))


class AdminDriverStatusActionView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]
    action_type = "deactivate"

    def post(self, request, driver_id: int):
        if not has_perm(request.user, "edit_drivers"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        driver = Driver.objects.select_related("user").filter(id=driver_id).first()
        if not driver or not is_branch_allowed(request.user, driver.branch_id):
            return Response({"detail": "Driver not found."}, status=status.HTTP_404_NOT_FOUND)

        if self.action_type == "deactivate":
            with transaction.atomic():
                driver.is_active = False
                driver.save(update_fields=["is_active"])
                driver.user.is_active = False
                driver.user.save(update_fields=["is_active"])
                blacklist_user_tokens(driver.user)
                AuditLog.objects.create(admin=request.user, action="driver_deactivated", target_type="driver", target_id=driver.id)
            return Response({"detail": "Driver deactivated."})

        if self.action_type == "activate":
            with transaction.atomic():
                driver.is_active = True
                driver.save(update_fields=["is_active"])
                driver.user.is_active = True
                driver.user.must_change_password = True
                driver.user.save(update_fields=["is_active", "must_change_password"])
                AuditLog.objects.create(admin=request.user, action="driver_reactivated", target_type="driver", target_id=driver.id)
            return Response({"detail": "Driver activated."})

        temp_pw = generate_temp_password()
        driver.user.set_password(temp_pw)
        driver.user.must_change_password = True
        driver.user.save(update_fields=["password", "must_change_password"])
        blacklist_user_tokens(driver.user)
        AuditLog.objects.create(admin=request.user, action="driver_password_reset", target_type="driver", target_id=driver.id)
        return Response({"temp_password": temp_pw})
