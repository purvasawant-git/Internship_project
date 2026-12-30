import re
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
from apps.categories.models import RideCategory
from apps.core.crypto import decrypt_sensitive_field, encrypt_sensitive_field
from apps.drivers.models import Driver, EmployeeProfile, EmploymentType
from apps.shifts.models import ShiftPunch


def _parse_iso_date(val) -> tuple[date | None, str | None]:
    if not val:
        return None, None
    try:
        return date.fromisoformat(str(val).strip()[:10]), None
    except ValueError:
        return None, f"Invalid date format '{val}'. Expected YYYY-MM-DD."


def _validate_category_branch(branch_id: int | None, ride_category_id) -> Response | None:
    if not ride_category_id:
        return None
    try:
        cat_id = int(ride_category_id)
    except (TypeError, ValueError):
        return Response({"ride_category_id": ["Invalid ride_category_id."]}, status=status.HTTP_400_BAD_REQUEST)
    cat = RideCategory.objects.filter(id=cat_id).first()
    if not cat:
        return Response({"detail": "Ride category not found.", "ride_category_id": ["Ride category not found."]}, status=status.HTTP_400_BAD_REQUEST)
    if cat.branch_id is not None and branch_id is not None and cat.branch_id != int(branch_id):
        msg = "Category does not belong to the selected branch."
        return Response({"detail": msg, "ride_category_id": [msg]}, status=status.HTTP_400_BAD_REQUEST)
    return None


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
            "disability_details": prof.disability_details,
            "blood_group": prof.blood_group,
            "address": prof.address,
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
    for plain in ("gender", "dl_number", "bank_name", "bank_ifsc", "disability_details", "blood_group", "address"):
        if plain in data:
            val = data[plain]
            setattr(prof, plain, val.strip() if isinstance(val, str) else val)
    for bf in ("is_disabled", "esic_is_eligible"):
        if bf in data:
            setattr(prof, bf, bool(data[bf]))
    if not prof.is_disabled:
        prof.disability_details = None
    elif not (prof.disability_details or "").strip():
        return "Disability details are required when disability is enabled."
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

        try:
            page = max(1, int(request.query_params.get("page", 1)))
        except (TypeError, ValueError):
            page = 1
        try:
            page_size = min(500, max(1, int(request.query_params.get("page_size", 25))))
        except (TypeError, ValueError):
            page_size = 25

        total = qs.count()
        total_pages = max(1, (total + page_size - 1) // page_size)
        offset = (page - 1) * page_size
        items_qs = qs[offset : offset + page_size]

        include_sensitive = has_perm(request.user, "view_sensitive_profile")
        return Response({
            "items": [serialize_driver(d, include_sensitive=include_sensitive) for d in items_qs],
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": total_pages,
        })

    def post(self, request):
        if not has_perm(request.user, "edit_drivers"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        name = (request.data.get("name") or "").strip()
        mobile = (request.data.get("mobile") or "").strip()
        if not name or not mobile:
            return Response({"detail": "name and mobile are required."}, status=status.HTTP_400_BAD_REQUEST)
        if not re.match(r"^[6-9]\d{9}$", mobile):
            return Response(
                {"detail": "Mobile number must be a valid 10-digit number starting with 6-9."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        branch_id = request.data.get("branch_id")
        if not branch_id:
            return Response({"detail": "branch_id is required."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            branch_id_int = int(branch_id)
        except (TypeError, ValueError):
            return Response({"detail": "Invalid branch_id."}, status=status.HTTP_400_BAD_REQUEST)
        if not is_branch_allowed(request.user, branch_id_int):
            return Response({"detail": "Branch not permitted."}, status=status.HTTP_403_FORBIDDEN)
        if Driver.objects.filter(mobile=mobile).exists() or User.objects.filter(username=mobile).exists():
            return Response({"detail": "Driver with this mobile already exists."}, status=status.HTTP_400_BAD_REQUEST)

        cat_err = _validate_category_branch(branch_id_int, request.data.get("ride_category_id"))
        if cat_err is not None:
            return cat_err

        is_active = bool(request.data.get("is_active", True))
        raw_pw = (request.data.get("password") or "").strip() or "driver@autoriders"
        has_salary_payload = any(
            k in request.data and request.data.get(k) not in (None, "")
            for k in ("basic", "hra", "convenience", "other_allowance", "overtime_rate")
        )
        salary_updates = {}
        if has_salary_payload:
            from decimal import Decimal, InvalidOperation
            for fld in ("basic", "hra", "convenience", "other_allowance", "overtime_rate"):
                raw_v = request.data.get(fld, 0)
                try:
                    dec_v = Decimal(str(raw_v if raw_v not in (None, "") else 0))
                except (InvalidOperation, TypeError, ValueError):
                    return Response({"detail": f"Invalid {fld} amount."}, status=status.HTTP_400_BAD_REQUEST)
                if dec_v < Decimal("0"):
                    return Response({"detail": f"{fld} cannot be negative."}, status=status.HTTP_400_BAD_REQUEST)
                salary_updates[fld] = dec_v

        try:
            with transaction.atomic():
                user = User.objects.create_user(
                    username=mobile,
                    mobile=mobile,
                    password=raw_pw,
                    user_type=UserType.DRIVER,
                    is_active=is_active,
                    must_change_password=True,
                )
                driver = Driver.objects.create(
                    user=user,
                    name=name,
                    mobile=mobile,
                    branch_id=branch_id_int,
                    ride_category_id=request.data.get("ride_category_id"),
                    source_company=request.data.get("source_company"),
                    employment_type=request.data.get("employment_type") or EmploymentType.REGULAR,
                    custom_reporting_from=request.data.get("custom_reporting_from"),
                    custom_reporting_to=request.data.get("custom_reporting_to"),
                    is_active=is_active,
                )
                profile_keys = (
                    "dob", "doj", "leaving_date", "dl_expiry", "gender", "dl_number",
                    "is_disabled", "disability_details", "blood_group", "address",
                    "pan_number", "bank_name", "bank_account_no", "bank_ifsc", "pf_number",
                )
                if has_perm(request.user, "view_sensitive_profile") or any(k in request.data for k in profile_keys):
                    err = _upsert_sensitive_profile(driver, request.data)
                    if err:
                        raise ValueError(err)

                if has_salary_payload:
                    from apps.chauffeur_management.attendance.rulebook import ist_today
                    from apps.payroll_inputs.services import upsert_effective_salary_package
                    from apps.payroll_inputs.views import _sync_salary_package_to_mongo
                    eff = ist_today().replace(day=1)
                    pkg = upsert_effective_salary_package(driver, eff, salary_updates, request.user)
                    _sync_salary_package_to_mongo(driver, pkg, request.user.id)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        return Response(
            {
                "driver": serialize_driver(driver, include_sensitive=has_perm(request.user, "view_sensitive_profile")),
                "temp_password": raw_pw,
            },
            status=status.HTTP_201_CREATED,
        )


class AdminDriverDetailView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request, driver_id: int):
        if not has_perm(request.user, "view_drivers"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        driver = Driver.objects.select_related("user", "branch", "ride_category", "sensitive_profile").filter(id=driver_id).first()
        if not driver or not is_branch_allowed(request.user, driver.branch_id):
            return Response({"detail": "Driver not found."}, status=status.HTTP_404_NOT_FOUND)
        data = serialize_driver(driver, include_sensitive=has_perm(request.user, "view_sensitive_profile"))
        shifts = ShiftPunch.objects.filter(driver=driver).order_by("-business_date", "-shift_no")[:10]
        data["recent_shifts"] = [
            {
                "id": s.id,
                "business_date": s.business_date.isoformat(),
                "shift_no": s.shift_no,
                "punch_in_at": s.punch_in_at.isoformat() if s.punch_in_at else None,
                "punch_out_at": s.punch_out_at.isoformat() if s.punch_out_at else None,
                "status": s.status,
                "category": s.category,
            }
            for s in shifts
        ]
        return Response(data)

    def patch(self, request, driver_id: int):
        if not has_perm(request.user, "edit_drivers"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        driver = Driver.objects.select_related("user", "sensitive_profile").filter(id=driver_id).first()
        if not driver or not is_branch_allowed(request.user, driver.branch_id):
            return Response({"detail": "Driver not found."}, status=status.HTTP_404_NOT_FOUND)

        with transaction.atomic():
            if "mobile" in request.data:
                new_mobile = (request.data.get("mobile") or "").strip()
                if not re.match(r"^[6-9]\d{9}$", new_mobile):
                    return Response(
                        {"detail": "Mobile number must be a valid 10-digit number starting with 6-9."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                if new_mobile != driver.mobile:
                    if Driver.objects.filter(mobile=new_mobile).exclude(id=driver.id).exists() or User.objects.filter(username=new_mobile).exclude(id=driver.user_id).exists():
                        return Response({"detail": "Driver with this mobile already exists."}, status=status.HTTP_400_BAD_REQUEST)
                    driver.mobile = new_mobile
                    if driver.user_id:
                        driver.user.username = new_mobile
                        driver.user.mobile = new_mobile
                        driver.user.save(update_fields=["username", "mobile"])
            for f in ("name", "source_company", "employment_type", "custom_reporting_from", "custom_reporting_to"):
                if f in request.data:
                    setattr(driver, f, request.data[f])
            target_branch_id = driver.branch_id
            if "branch_id" in request.data:
                bid = request.data["branch_id"]
                if bid and not is_branch_allowed(request.user, int(bid)):
                    return Response({"detail": "Branch not permitted."}, status=status.HTTP_403_FORBIDDEN)
                target_branch_id = int(bid) if bid else None
            target_cat_id = request.data["ride_category_id"] if "ride_category_id" in request.data else driver.ride_category_id
            cat_err = _validate_category_branch(target_branch_id, target_cat_id)
            if cat_err is not None:
                return cat_err
            driver.branch_id = target_branch_id
            if "ride_category_id" in request.data:
                driver.ride_category_id = target_cat_id
            driver.save()

            if has_perm(request.user, "view_sensitive_profile"):
                err = _upsert_sensitive_profile(driver, request.data)
                if err:
                    return Response({"detail": err}, status=status.HTTP_400_BAD_REQUEST)
        return Response(serialize_driver(driver, include_sensitive=has_perm(request.user, "view_sensitive_profile")))

    def put(self, request, driver_id: int):
        return self.patch(request, driver_id)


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
                driver.deactivated_by_branch = False
                driver.save(update_fields=["is_active", "deactivated_by_branch"])
                driver.user.is_active = False
                driver.user.save(update_fields=["is_active"])
                blacklist_user_tokens(driver.user)
                AuditLog.objects.create(admin=request.user, action="driver_deactivated", target_type="driver", target_id=driver.id)
            return Response({"detail": "Driver deactivated."})

        if self.action_type == "activate":
            with transaction.atomic():
                driver.is_active = True
                driver.deactivated_by_branch = False
                driver.save(update_fields=["is_active", "deactivated_by_branch"])
                driver.user.is_active = True
                driver.user.must_change_password = True
                driver.user.save(update_fields=["is_active", "must_change_password"])
                AuditLog.objects.create(admin=request.user, action="driver_reactivated", target_type="driver", target_id=driver.id)
            return Response({"detail": "Driver activated."})

        temp_pw = (request.data.get("password") or "").strip() or "driver@autoriders"
        driver.user.set_password(temp_pw)
        driver.user.must_change_password = True
        driver.user.save(update_fields=["password", "must_change_password"])
        blacklist_user_tokens(driver.user)
        AuditLog.objects.create(admin=request.user, action="driver_password_reset", target_type="driver", target_id=driver.id)
        return Response({"temp_password": temp_pw})
