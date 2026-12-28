from datetime import date
from django.db import transaction
from django.db.models import Q
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenRefreshView

from apps.accounts.authentication import DriverJWTAuthentication, blacklist_refresh_token, blacklist_user_tokens
from apps.accounts.models import User, UserType
from apps.accounts.ratelimit import check_login_lockout, clear_failed_logins, record_failed_login
from apps.accounts.rbac import LoginRateThrottle
from apps.categories.models import RideCategory
from apps.drivers.models import Driver, EmployeeProfile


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
    throttle_classes = [LoginRateThrottle]

    def post(self, request):
        identifier = (request.data.get("mobile") or request.data.get("login_id") or "").strip()
        password = (request.data.get("password") or "").strip()
        if not identifier or not password:
            return Response({"detail": "Mobile and password are required."}, status=status.HTTP_400_BAD_REQUEST)

        locked, _ = check_login_lockout("driver", identifier)
        if locked:
            return Response({"detail": "Too many failed login attempts. Try again later."}, status=status.HTTP_429_TOO_MANY_REQUESTS)

        user = (
            User.objects.select_related("driver_profile", "driver_profile__branch")
            .filter(Q(username=identifier) | Q(mobile=identifier), user_type=UserType.DRIVER, is_active=True)
            .first()
        )
        driver = getattr(user, "driver_profile", None) if user else None
        if not user or not driver or not driver.is_active or not user.check_password(password):
            record_failed_login("driver", identifier)
            return Response({"detail": "Invalid credentials."}, status=status.HTTP_401_UNAUTHORIZED)

        clear_failed_logins("driver", identifier)
        refresh = RefreshToken.for_user(user)
        refresh["user_type"] = UserType.DRIVER
        return Response({
            "access_token": str(refresh.access_token),
            "refresh_token": str(refresh),
            "token_type": "bearer",
            "must_change_password": user.must_change_password,
            "driver_name": driver.name,
            "mobile": driver.mobile,
        })


class DriverRefreshView(TokenRefreshView):
    authentication_classes = []
    permission_classes = [AllowAny]


class DriverLogoutView(APIView):
    authentication_classes = [DriverJWTAuthentication]

    def post(self, request):
        raw_refresh = (request.data.get("refresh_token") or request.data.get("refresh") or "").strip()
        if raw_refresh:
            blacklist_refresh_token(raw_refresh)
        else:
            blacklist_user_tokens(request.user)
        return Response({"detail": "Logged out successfully."})


class DriverMeView(APIView):
    authentication_classes = [DriverJWTAuthentication]

    def get(self, request):
        driver = Driver.objects.select_related("branch", "ride_category").get(user=request.user)
        prof = EmployeeProfile.objects.filter(driver=driver).first()
        return Response({
            "id": driver.id,
            "name": driver.name,
            "mobile": driver.mobile,
            "branch_id": driver.branch_id,
            "branch": driver.branch.name if driver.branch_id else None,
            "must_change_password": request.user.must_change_password,
            "dob": prof.dob.isoformat() if (prof and prof.dob) else None,
            "dl_number": prof.dl_number if prof else None,
            "dl_expiry": prof.dl_expiry.isoformat() if (prof and prof.dl_expiry) else None,
            "ride_category": driver.ride_category.name if driver.ride_category_id else None,
            "default_category": driver.ride_category.name if driver.ride_category_id else None,
            "ride_category_id": driver.ride_category_id,
            "reporting_from": driver.reporting_from,
            "reporting_to": driver.reporting_to,
            "working_hours_display": driver.working_hours_display,
        })


class DriverVerifyPasswordView(APIView):
    authentication_classes = [DriverJWTAuthentication]

    def post(self, request):
        pw = (request.data.get("password") or "").strip()
        if not request.user.check_password(pw):
            return Response({"detail": "Incorrect password."}, status=status.HTTP_401_UNAUTHORIZED)
        return Response({"valid": True})


class DriverChangePasswordView(APIView):
    authentication_classes = [DriverJWTAuthentication]

    def post(self, request):
        old_pw = (request.data.get("old_password") or "").strip()
        new_pw = (request.data.get("new_password") or "").strip()
        if not request.user.check_password(old_pw):
            return Response({"detail": "Incorrect current password."}, status=status.HTTP_401_UNAUTHORIZED)
        err = _validate_new_password(new_pw)
        if err:
            return Response({"detail": err}, status=status.HTTP_400_BAD_REQUEST)
        request.user.set_password(new_pw)
        request.user.must_change_password = False
        request.user.save(update_fields=["password", "must_change_password"])
        blacklist_user_tokens(request.user)
        return Response({"detail": "Password changed successfully."})


class DriverFirstLoginPasswordView(APIView):
    authentication_classes = [DriverJWTAuthentication]

    def post(self, request):
        new_pw = (request.data.get("new_password") or "").strip()
        err = _validate_new_password(new_pw)
        if err:
            return Response({"detail": err}, status=status.HTTP_400_BAD_REQUEST)
        request.user.set_password(new_pw)
        request.user.must_change_password = False
        request.user.save(update_fields=["password", "must_change_password"])
        return Response({"detail": "Password updated successfully."})


class DriverResetPasswordView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [LoginRateThrottle]

    def post(self, request):
        mobile = (request.data.get("mobile") or "").strip()
        dob_str = (request.data.get("dob") or "").strip()[:10]
        new_pw = (request.data.get("new_password") or "").strip()
        if not mobile or not dob_str or not new_pw:
            return Response({"detail": "mobile, dob, and new_password are required."}, status=status.HTTP_400_BAD_REQUEST)
        err = _validate_new_password(new_pw)
        if err:
            return Response({"detail": err}, status=status.HTTP_400_BAD_REQUEST)
        try:
            dob_val = date.fromisoformat(dob_str)
        except ValueError:
            return Response({"detail": "Invalid dob format. Expected YYYY-MM-DD."}, status=status.HTTP_400_BAD_REQUEST)

        driver = Driver.objects.select_related("user").filter(mobile=mobile, is_active=True).first()
        prof = EmployeeProfile.objects.filter(driver=driver, dob=dob_val).first() if driver else None
        if not driver or not prof:
            return Response({"detail": "Driver details did not match."}, status=status.HTTP_404_NOT_FOUND)

        driver.user.set_password(new_pw)
        driver.user.must_change_password = False
        driver.user.save(update_fields=["password", "must_change_password"])
        blacklist_user_tokens(driver.user)
        return Response({"detail": "Password reset successfully."})


class DriverProfileSetupView(APIView):
    authentication_classes = [DriverJWTAuthentication]

    def post(self, request):
        driver = request.user.driver_profile
        prof, _ = EmployeeProfile.objects.get_or_create(driver=driver)
        if request.data.get("dob"):
            try:
                prof.dob = date.fromisoformat(str(request.data["dob"])[:10])
            except ValueError:
                return Response({"detail": "Invalid dob format."}, status=status.HTTP_400_BAD_REQUEST)
        if request.data.get("dl_number"):
            prof.dl_number = str(request.data["dl_number"]).strip()
        if request.data.get("dl_expiry"):
            try:
                prof.dl_expiry = date.fromisoformat(str(request.data["dl_expiry"])[:10])
            except ValueError:
                return Response({"detail": "Invalid dl_expiry format."}, status=status.HTTP_400_BAD_REQUEST)
        prof.save()
        if request.data.get("ride_category_id"):
            cat = RideCategory.objects.filter(id=int(request.data["ride_category_id"]), is_active=True).first()
            if cat:
                driver.ride_category = cat
                driver.save(update_fields=["ride_category"])
        elif request.data.get("default_category"):
            cat_name = str(request.data["default_category"]).strip()
            qs = RideCategory.objects.filter(name__iexact=cat_name, is_active=True)
            cat = (qs.filter(branch_id=driver.branch_id).first() if driver.branch_id else None) or qs.first()
            if cat:
                driver.ride_category = cat
                driver.save(update_fields=["ride_category"])
        return Response({"detail": "Profile updated."})


class DriverDefaultCategoryView(APIView):
    authentication_classes = [DriverJWTAuthentication]

    def patch(self, request):
        return self.post(request)

    def post(self, request):
        driver = request.user.driver_profile
        cat_id = request.data.get("ride_category_id")
        cat_name = (
            request.data.get("default_category")
            or request.data.get("category")
            or request.data.get("ride_category")
            or ""
        ).strip()
        cat = None
        if cat_id:
            cat = RideCategory.objects.filter(id=int(cat_id), is_active=True).first()
        elif cat_name:
            qs = RideCategory.objects.filter(name__iexact=cat_name, is_active=True)
            if driver.branch_id:
                cat = qs.filter(branch_id=driver.branch_id).first() or qs.first()
            else:
                cat = qs.first()
        if not cat:
            return Response({"detail": "Category not found."}, status=status.HTTP_404_NOT_FOUND)
        driver.ride_category = cat
        driver.save(update_fields=["ride_category"])
        return Response({"detail": "Default category updated.", "ride_category": cat.name, "ride_category_id": cat.id})
