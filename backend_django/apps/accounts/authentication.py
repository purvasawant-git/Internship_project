from django.core.cache import cache
from rest_framework import authentication, exceptions
from apps.accounts.models import AdminUser
from apps.accounts.security import decode_access_token
from apps.drivers.models import Driver

AUTH_CACHE_TTL = 60  # seconds


def _driver_cache_key(driver_id: int) -> str:
    return f"auth:driver:{driver_id}"


def _admin_cache_key(admin_id: int) -> str:
    return f"auth:admin:{admin_id}"


def invalidate_driver_cache(driver_id: int) -> None:
    cache.delete(_driver_cache_key(driver_id))


def invalidate_admin_cache(admin_id: int) -> None:
    cache.delete(_admin_cache_key(admin_id))


def _extract_bearer_token(request) -> str | None:
    auth_header = authentication.get_authorization_header(request).decode("utf-8")
    if not auth_header:
        return None
    parts = auth_header.split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise exceptions.AuthenticationFailed("Invalid Authorization header.")
    return parts[1]


class DriverJWTAuthentication(authentication.BaseAuthentication):
    """
    Authenticates Driver JWTs with Redis-cached token_version & active-status verification.
    Eliminates per-request DB JOINs under 300+ driver RPS.
    """

    def authenticate_header(self, request):
        return "Bearer"

    def authenticate(self, request):
        token = _extract_bearer_token(request)
        if not token:
            return None

        payload = decode_access_token(token)
        if not payload or payload.get("role") != "driver":
            raise exceptions.AuthenticationFailed("Invalid or expired driver token.")

        try:
            driver_id = int(payload.get("sub"))
        except (TypeError, ValueError):
            raise exceptions.AuthenticationFailed("Invalid driver token subject.")

        token_tv = payload.get("tv")
        if token_tv is None:
            raise exceptions.AuthenticationFailed("Token missing version claim.")

        cached = cache.get(_driver_cache_key(driver_id))
        if cached is not None:
            if not cached["is_active"] or int(cached["token_version"]) != int(token_tv):
                raise exceptions.AuthenticationFailed("Session expired or revoked.")
            # Fetch lightweight Driver only if view needs full model, or attach cached attrs
            driver = Driver(
                id=cached["id"],
                name=cached["name"],
                mobile=cached["mobile"],
                login_id=cached["login_id"],
                branch_id=cached["branch_id"],
                category_id=cached["category_id"],
                ride_category=cached["ride_category"],
                default_category=cached["default_category"],
                must_change_password=cached["must_change_password"],
                is_active=cached["is_active"],
                token_version=cached["token_version"],
            )
            driver._cached_branch_name = cached.get("branch_name")
            return (driver, payload)

        driver = (
            Driver.objects.select_related("branch", "category")
            .filter(id=driver_id)
            .first()
        )
        if not driver:
            raise exceptions.AuthenticationFailed("Driver not found.")

        cache.set(
            _driver_cache_key(driver_id),
            {
                "id": driver.id,
                "name": driver.name,
                "mobile": driver.mobile,
                "login_id": driver.login_id,
                "branch_id": driver.branch_id,
                "branch_name": driver.branch.name if driver.branch_id else None,
                "category_id": driver.category_id,
                "ride_category": driver.ride_category,
                "default_category": driver.default_category,
                "must_change_password": driver.must_change_password,
                "is_active": driver.is_active,
                "token_version": driver.token_version,
            },
            timeout=AUTH_CACHE_TTL,
        )

        if not driver.is_active or int(driver.token_version) != int(token_tv):
            raise exceptions.AuthenticationFailed("Session expired or revoked.")

        return (driver, payload)


class AdminJWTAuthentication(authentication.BaseAuthentication):
    """
    Authenticates AdminUser JWTs with token_version revocation and Redis caching.
    """

    def authenticate_header(self, request):
        return "Bearer"

    def authenticate(self, request):
        token = _extract_bearer_token(request)
        if not token:
            return None

        payload = decode_access_token(token)
        if not payload or payload.get("type") != "admin":
            raise exceptions.AuthenticationFailed("Invalid or expired admin token.")

        try:
            admin_id = int(payload.get("sub"))
        except (TypeError, ValueError):
            raise exceptions.AuthenticationFailed("Invalid admin token subject.")

        token_tv = payload.get("tv")
        if token_tv is None:
            raise exceptions.AuthenticationFailed("Token missing version claim.")

        admin = (
            AdminUser.objects.select_related("branch", "custom_role")
            .prefetch_related("allowed_branches", "allowed_categories", "custom_role__permissions")
            .filter(id=admin_id)
            .first()
        )
        if not admin or not admin.is_active or int(admin.token_version) != int(token_tv):
            raise exceptions.AuthenticationFailed("Admin session expired or revoked.")

        return (admin, payload)
