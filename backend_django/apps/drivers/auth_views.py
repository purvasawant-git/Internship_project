from datetime import date, timedelta
from django.conf import settings
from django.db import transaction
from django.db.models import Q
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.authentication import DriverJWTAuthentication, invalidate_driver_cache
from apps.accounts.ratelimit import check_login_lockout, clear_failed_logins, record_failed_login
from apps.accounts.security import create_access_token, hash_password, verify_password
from apps.categories.models import RideCategory
from apps.drivers.models import Driver


def _validate_new_password(pw: str) -> str | None:
    pw = (pw or "").strip()
    if len(pw) < 8 or not any(ch.isdigit() for ch in pw):
        return "Password must be at least 8 characters long and contain at least 1 digit."
    if pw == "driver@autoriders":
        return "New password cannot be the default reset password."
    return None


class DriverLoginView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        identifier = (request.data.get("mobile") or request.data.get("login_id") or "").strip()
        password = (request.data.get("password") or "").strip()
        if not identifier or not password:
            return Response({"detail": "Mobile/login ID and password are required."}, status=status.HTTP_400_BAD_REQUEST)

        locked, _ = check_login_lockout("driver", identifier)
        if locked:
            return Response({"detail": "Too many failed login attempts. Try again later."}, status=status.HTTP_429_TOO_MANY_REQUESTS)

        driver = Driver.objects.select_related("branch").filter(
            Q(mobile=identifier) | Q(login_id=identifier),
            is_active=True,
        ).first()

        if not driver or not verify_password(password, driver.password_hash):
            record_failed_login("driver", identifier)
            return Response({"detail": "Invalid credentials."}, status=status.HTTP_401_UNAUTHORIZED)

        clear_failed_logins("driver", identifier)
        token = create_access_token(
            {"sub": str(driver.id), "role": "driver"},
            expires_delta=timedelta(days=settings.DRIVER_TOKEN_DAYS),
            token_version=driver.token_version,
        )
        return Response({
            "access_token": token,
            "token_type": "bearer",
            "must_change_password": driver.must_change_password,
            "driver_name": driver.name,
            "login_id": driver.login_id,
            "mobile": driver.mobile,
        })


class DriverMeView(APIView):
    authentication_classes = [DriverJWTAuthentication]

    def get(self, request):
        driver = Driver.objects.select_related("branch", "category").get(id=request.user.id)
        return Response({
            "id": driver.id,
            "name": driver.name,
            "mobile": driver.mobile,
            "login_id": driver.login_id,
            "branch_id": driver.branch_id,
            "branch": driver.branch.name if driver.branch_id else None,
            "must_change_password": driver.must_change_password,
            "dob": driver.dob.isoformat() if driver.dob else None,
            "dl_number": driver.dl_number,
            "dl_expiry": driver.dl_expiry.isoformat() if driver.dl_expiry else None,
            "default_category": driver.default_category or driver.ride_category,
            "reporting_from": driver.reporting_from,
            "reporting_to": driver.reporting_to,
            "working_hours_display": driver.working_hours_display,
        })


class DriverLogoutView(APIView):
    authentication_classes = [DriverJWTAuthentication]

    def post(self, request):
        with transaction.atomic():
            driver = Driver.objects.select_for_update().get(id=request.user.id)
            driver.token_version += 1
            driver.save(update_fields=["token_version"])
        invalidate_driver_cache(driver.id)
        return Response({"detail": "Logged out successfully."})


class DriverVerifyPasswordView(APIView):
    authentication_classes = [DriverJWTAuthentication]

    def post(self, request):
        current_pw = (request.data.get("current_password") or "").strip()
        driver = Driver.objects.get(id=request.user.id)
        if not verify_password(current_pw, driver.password_hash):
            return Response({"detail": "Incorrect current password."}, status=status.HTTP_401_UNAUTHORIZED)
        return Response({"detail": "Password verified."})


class DriverChangePasswordView(APIView):
    authentication_classes = [DriverJWTAuthentication]

    def post(self, request):
        old_pw = (request.data.get("old_password") or "").strip()
        new_pw = (request.data.get("new_password") or "").strip()
        driver = Driver.objects.get(id=request.user.id)
        if not verify_password(old_pw, driver.password_hash):
            return Response({"detail": "Incorrect old password."}, status=status.HTTP_401_UNAUTHORIZED)
        err = _validate_new_password(new_pw)
        if err:
            return Response({"detail": err}, status=status.HTTP_400_BAD_REQUEST)
        driver.password_hash = hash_password(new_pw)
        driver.must_change_password = False
        driver.save(update_fields=["password_hash", "must_change_password"])
        invalidate_driver_cache(driver.id)
        return Response({"detail": "Password changed successfully."})


class DriverFirstLoginPasswordView(APIView):
    authentication_classes = [DriverJWTAuthentication]

    def post(self, request):
        new_pw = (request.data.get("new_password") or "").strip()
        err = _validate_new_password(new_pw)
        if err:
            return Response({"detail": err}, status=status.HTTP_400_BAD_REQUEST)
        driver = Driver.objects.get(id=request.user.id)
        driver.password_hash = hash_password(new_pw)
        driver.must_change_password = False
        driver.save(update_fields=["password_hash", "must_change_password"])
        invalidate_driver_cache(driver.id)
        return Response({"detail": "Password set successfully."})


def _find_branch_safe_category(driver: Driver, cat_name: str) -> RideCategory | None:
    """Prevent drivers from switching branches by choosing another branch's category."""
    qs = RideCategory.objects.filter(name__iexact=cat_name, is_active=True)
    if driver.branch_id:
        qs = qs.filter(Q(branch_id=driver.branch_id) | Q(branches__id=driver.branch_id) | Q(is_global=True)).distinct()
    else:
        qs = qs.filter(is_global=True)
    return qs.first()


class DriverProfileSetupView(APIView):
    authentication_classes = [DriverJWTAuthentication]

    def post(self, request):
        driver = Driver.objects.get(id=request.user.id)
        for field in ("name", "mobile", "dl_number"):
            val = (request.data.get(field) or "").strip()
            if val:
                setattr(driver, field, val)
        for d_field in ("dob", "dl_expiry"):
            val = (request.data.get(d_field) or "").strip()
            if val:
                try:
                    setattr(driver, d_field, date.fromisoformat(val[:10]))
                except ValueError:
                    return Response({"detail": f"Invalid {d_field} format. Expected YYYY-MM-DD."}, status=status.HTTP_400_BAD_REQUEST)

        cat_name = (request.data.get("default_category") or "").strip()
        if cat_name:
            cat = _find_branch_safe_category(driver, cat_name)
            if not cat:
                return Response({"detail": "Selected category is not available for your branch."}, status=status.HTTP_403_FORBIDDEN)
            driver.category = cat
            driver.ride_category = cat.name
            driver.default_category = cat.name

        driver.save()
        invalidate_driver_cache(driver.id)
        return Response({"detail": "Profile updated successfully."})


class DriverDefaultCategoryView(APIView):
    authentication_classes = [DriverJWTAuthentication]

    def patch(self, request):
        cat_name = (request.data.get("default_category") or "").strip()
        if not cat_name:
            return Response({"detail": "default_category is required."}, status=status.HTTP_400_BAD_REQUEST)
        driver = Driver.objects.get(id=request.user.id)
        cat = _find_branch_safe_category(driver, cat_name)
        if not cat:
            return Response({"detail": "Selected category is not available for your branch."}, status=status.HTTP_403_FORBIDDEN)
        driver.category = cat
        driver.ride_category = cat.name
        driver.default_category = cat.name
        driver.save(update_fields=["category", "ride_category", "default_category"])
        invalidate_driver_cache(driver.id)
        return Response({"detail": "Default category updated.", "default_category": cat.name})
