import os
from .base import *  # noqa: F401, F403

DEBUG = False
ENABLE_DJANGO_ADMIN = False

if not os.getenv("SENSITIVE_DATA_KEY"):
    raise RuntimeError("SENSITIVE_DATA_KEY must be set in production (never fall back to JWT_SECRET).")

if SECRET_KEY.startswith("dev-insecure") or JWT_SECRET.startswith("dev-insecure"):  # noqa: F405
    raise RuntimeError("DJANGO_SECRET_KEY and JWT_SECRET must be set in production.")

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = True
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
