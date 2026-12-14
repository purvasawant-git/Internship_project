from rest_framework import exceptions
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import UserType


def blacklist_user_tokens(user) -> int:
    """Blacklist all outstanding refresh tokens for a user (logout-everywhere / deactivation / demotion)."""
    count = 0
    for token in OutstandingToken.objects.filter(user=user):
        _, created = BlacklistedToken.objects.get_or_create(token=token)
        if created:
            count += 1
    return count


def blacklist_refresh_token(raw_refresh: str) -> None:
    """Blacklist a single device's refresh token on logout."""
    try:
        token = RefreshToken(raw_refresh)
        token.blacklist()
    except TokenError as exc:
        raise exceptions.AuthenticationFailed("Invalid or expired refresh token.") from exc


class AdminJWTAuthentication(JWTAuthentication):
    """SimpleJWT authentication for portal admins (checks User.is_active per request)."""

    def get_user(self, validated_token):
        user = super().get_user(validated_token)
        if user.user_type != UserType.ADMIN:
            raise exceptions.AuthenticationFailed("Admin access required.")
        return user


class DriverJWTAuthentication(JWTAuthentication):
    """SimpleJWT authentication for mobile drivers (checks User.is_active & Driver.is_active)."""

    def get_user(self, validated_token):
        user = super().get_user(validated_token)
        if user.user_type != UserType.DRIVER:
            raise exceptions.AuthenticationFailed("Driver access required.")
        driver = getattr(user, "driver_profile", None)
        if not driver or not driver.is_active:
            raise exceptions.AuthenticationFailed("Driver account is inactive.")
        return user
