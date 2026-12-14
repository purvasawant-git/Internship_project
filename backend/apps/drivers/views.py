import csv
from datetime import date
from django.db import transaction
from django.db.models import Q
from django.http import HttpResponse
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.authentication import AdminJWTAuthentication, invalidate_driver_cache
from apps.accounts.rbac import RBACPermission, can, get_allowed_branches, get_allowed_categories, is_branch_allowed
from apps.accounts.security import generate_temp_password, hash_password
from apps.categories.models import RideCategory
from apps.core.crypto import decrypt_sensitive_field, encrypt_sensitive_field
from apps.drivers.models import Driver
from apps.shifts.models import ShiftPunch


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


def _serialize_driver(d: Driver, include_sensitive: bool = False) -> dict:
    data = {
        "id": d.id,
        "name": d.name,
        "mobile": d.mobile,
        "login_id": d.login_id,
        "login_type": d.login_type,
        "branch_id": d.branch_id,
        "branch_name": d.branch.name if d.branch_id else None,
        "ride_category_id": d.category_id,
        "ride_category": d.category.name if d.category_id else d.ride_category,
        "default_category": d.default_category or (d.category.name if d.category_id else d.ride_category),
        "reporting_from": d.reporting_from,
        "reporting_to": d.reporting_to,
        "custom_reporting_from": d.custom_reporting_from,
        "custom_reporting_to": d.custom_reporting_to,
        "working_hours_display": d.working_hours_display,
        "dob": d.dob.isoformat() if d.dob else None,
        "dl_number": d.dl_number,
        "dl_expiry": d.dl_expiry.isoformat() if d.dl_expiry else None,
        "emp_code": d.emp_code,
        "doj": d.doj.isoformat() if d.doj else None,
        "designation": d.designation,
        "employment_type": d.employment_type,
        "bank_name": d.bank_name,
        "bank_ifsc": d.bank_ifsc,
        "pf_number": d.pf_number,
        "esic_number": d.esic_number,
        "uan_number": d.uan_number,
        "is_active": d.is_active,
        "must_change_password": d.must_change_password,
        "created_at": d.created_at.isoformat() if d.created_at else None,
    }
    if include_sensitive:
        data["pan_number"] = _safe_decrypt(d.pan_number)
        data["bank_account_no"] = _safe_decrypt(d.bank_account_no)
    return data


class AdminDriverListCreateView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def _scoped_qs(self, admin):
        qs = Driver.objects.select_related("branch", "category").order_by("name")
        allowed_branches = get_allowed_branches(admin)
        if allowed_branches is not None:
            qs = qs.filter(branch_id__in=allowed_branches)
        allowed_cats = get_allowed_categories(admin)
        if allowed_cats is not None:
            qs = qs.filter(category_id__in=allowed_cats)
        return qs

    def get(self, request):
        if not can(request.user, "view", "drivers"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        qs = self._scoped_qs(request.user)
        search = (request.query_params.get("search") or "").strip()
        if search:
            qs = qs.filter(Q(name__icontains=search) | Q(mobile__icontains=search) | Q(emp_code__icontains=search))
        branch_id = request.query_params.get("branch_id")
        if branch_id:
            qs = qs.filter(branch_id=branch_id)
        if request.query_params.get("is_active") is not None:
            qs = qs.filter(is_active=request.query_params.get("is_active").lower() == "true")

        page = max(1, int(request.query_params.get("page", 1)))
        limit = min(500, max(1, int(request.query_params.get("limit", 50))))
        total = qs.count()
        items = qs[(page - 1) * limit : page * limit]
        return Response({
            "total": total,
            "page": page,
            "limit": limit,
            "items": [_serialize_driver(d, include_sensitive=True) for d in items],
        })

    def post(self, request):
        if not can(request.user, "create", "drivers"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        name = (request.data.get("name") or "").strip()
        mobile = (request.data.get("mobile") or "").strip()
        if not name or not mobile:
            return Response({"detail": "Name and mobile/login identifier are required."}, status=status.HTTP_400_BAD_REQUEST)

        branch_id = request.data.get("branch_id")
        if branch_id and not is_branch_allowed(request.user, branch_id):
            return Response({"detail": "Branch not permitted."}, status=status.HTTP_403_FORBIDDEN)

        cat = None
        if request.data.get("ride_category_id"):
            cat = RideCategory.objects.filter(id=request.data["ride_category_id"], is_active=True).first()
            if not cat:
                return Response({"detail": "Ride category not found."}, status=status.HTTP_404_NOT_FOUND)
            if cat.branch_id and not cat.is_global and not is_branch_allowed(request.user, cat.branch_id):
                return Response({"detail": "Category branch not permitted."}, status=status.HTTP_403_FORBIDDEN)

        dob, err = _parse_iso_date(request.data.get("dob"))
        if err:
            return Response({"detail": err}, status=status.HTTP_400_BAD_REQUEST)
        dl_exp, err = _parse_iso_date(request.data.get("dl_expiry"))
        if err:
            return Response({"detail": err}, status=status.HTTP_400_BAD_REQUEST)
        doj, err = _parse_iso_date(request.data.get("doj"))
        if err:
            return Response({"detail": err}, status=status.HTTP_400_BAD_REQUEST)

        raw_pw = (request.data.get("password") or "driver@autoriders").strip()
        with transaction.atomic():
            if Driver.objects.select_for_update().filter(mobile=mobile, is_active=True).exists():
                return Response({"detail": "An active driver with this mobile already exists."}, status=status.HTTP_409_CONFLICT)

            driver = Driver.objects.create(
                name=name,
                mobile=mobile,
                login_id=(request.data.get("login_id") or mobile).strip(),
                login_type=(request.data.get("login_type") or "mobile").strip(),
                password_hash=hash_password(raw_pw),
                must_change_password=bool(request.data.get("must_change_password", True)),
                branch_id=branch_id or (cat.branch_id if cat and not cat.is_global else None),
                category=cat,
                ride_category=cat.name if cat else request.data.get("ride_category"),
                default_category=cat.name if cat else request.data.get("default_category"),
                custom_reporting_from=request.data.get("custom_reporting_from"),
                custom_reporting_to=request.data.get("custom_reporting_to"),
                dob=dob,
                dl_number=request.data.get("dl_number"),
                dl_expiry=dl_exp,
                emp_code=request.data.get("emp_code") or None,
                doj=doj,
                designation=request.data.get("designation") or "Driver",
                employment_type=request.data.get("employment_type") or "regular",
                pan_number=encrypt_sensitive_field(request.data.get("pan_number")),
                bank_name=request.data.get("bank_name"),
                bank_account_no=encrypt_sensitive_field(request.data.get("bank_account_no")),
                bank_ifsc=request.data.get("bank_ifsc"),
                pf_number=request.data.get("pf_number"),
                esic_number=request.data.get("esic_number"),
                uan_number=request.data.get("uan_number"),
            )
        return Response(_serialize_driver(driver, include_sensitive=True), status=status.HTTP_201_CREATED)


class AdminDriverDetailView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request, driver_id: int):
        if not can(request.user, "view", "drivers"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        driver = Driver.objects.select_related("branch", "category").filter(id=driver_id).first()
        if not driver or not is_branch_allowed(request.user, driver.branch_id):
            return Response({"detail": "Driver not found."}, status=status.HTTP_404_NOT_FOUND)
        data = _serialize_driver(driver, include_sensitive=True)
        shifts = ShiftPunch.objects.filter(driver=driver).order_by("-punch_in_at")[:5]
        data["recent_shifts"] = [
            {"id": s.id, "business_date": s.business_date.isoformat(), "status": s.status}
            for s in shifts
        ]
        return Response(data)

    def patch(self, request, driver_id: int):
        if not can(request.user, "edit", "drivers"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        driver = Driver.objects.filter(id=driver_id).first()
        if not driver or not is_branch_allowed(request.user, driver.branch_id):
            return Response({"detail": "Driver not found."}, status=status.HTTP_404_NOT_FOUND)

        if "branch_id" in request.data and request.data["branch_id"]:
            if not is_branch_allowed(request.user, request.data["branch_id"]):
                return Response({"detail": "Target branch not permitted."}, status=status.HTTP_403_FORBIDDEN)
            driver.branch_id = request.data["branch_id"]

        if "ride_category_id" in request.data and request.data["ride_category_id"]:
            cat = RideCategory.objects.filter(id=request.data["ride_category_id"], is_active=True).first()
            if not cat:
                return Response({"detail": "Ride category not found."}, status=status.HTTP_404_NOT_FOUND)
            if cat.branch_id and not cat.is_global and not is_branch_allowed(request.user, cat.branch_id):
                return Response({"detail": "Category branch not permitted."}, status=status.HTTP_403_FORBIDDEN)
            driver.category = cat
            driver.ride_category = cat.name
            driver.default_category = cat.name

        for date_field in ("dob", "dl_expiry", "doj"):
            if date_field in request.data:
                parsed, err = _parse_iso_date(request.data[date_field])
                if err:
                    return Response({"detail": err}, status=status.HTTP_400_BAD_REQUEST)
                setattr(driver, date_field, parsed)

        for field in ("name", "mobile", "login_id", "dl_number", "emp_code", "designation", "employment_type", "bank_name", "bank_ifsc", "pf_number", "esic_number", "uan_number", "custom_reporting_from", "custom_reporting_to"):
            if field in request.data:
                setattr(driver, field, request.data[field])

        if "pan_number" in request.data:
            driver.pan_number = encrypt_sensitive_field(request.data["pan_number"])
        if "bank_account_no" in request.data:
            driver.bank_account_no = encrypt_sensitive_field(request.data["bank_account_no"])

        driver.save()
        invalidate_driver_cache(driver.id)
        return Response(_serialize_driver(driver, include_sensitive=True))


class AdminDriverActionView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]
    action_type = "deactivate"

    def post(self, request, driver_id: int):
        if not can(request.user, "edit", "drivers"):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        driver = Driver.objects.filter(id=driver_id).first()
        if not driver or not is_branch_allowed(request.user, driver.branch_id):
            return Response({"detail": "Driver not found."}, status=status.HTTP_404_NOT_FOUND)
        temp_password = None
        if self.action_type == "activate":
            driver.is_active = True
        elif self.action_type == "deactivate":
            driver.is_active = False
            driver.token_version += 1
        elif self.action_type == "reset_password":
            temp_password = generate_temp_password()
            driver.password_hash = hash_password(temp_password)
            driver.must_change_password = True
            driver.token_version += 1
        driver.save()
        invalidate_driver_cache(driver.id)
        payload = {"detail": f"Driver {self.action_type} completed."}
        if temp_password is not None:
            payload["temp_password"] = temp_password
        return Response(payload)


class AdminDriverExportView(APIView):
    authentication_classes = [AdminJWTAuthentication]
    permission_classes = [RBACPermission]

    def get(self, request):
        if not (can(request.user, "view", "drivers") and can(request.user, "export", "drivers")):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        qs = Driver.objects.select_related("branch", "category").order_by("name")
        allowed_branches = get_allowed_branches(request.user)
        if allowed_branches is not None:
            qs = qs.filter(branch_id__in=allowed_branches)
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="drivers.csv"'
        writer = csv.writer(response)
        writer.writerow(["ID", "Emp Code", "Name", "Mobile", "Branch", "Category", "Designation", "Active"])
        for d in qs:
            writer.writerow([d.id, d.emp_code or "", d.name, d.mobile, d.branch.name if d.branch_id else "", d.category.name if d.category_id else (d.ride_category or ""), d.designation or "", d.is_active])
        return response
