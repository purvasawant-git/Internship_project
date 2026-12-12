import os
from .base import *  # noqa: F401, F403

DEBUG = False

if not os.getenv("SENSITIVE_DATA_KEY"):
    raise RuntimeError("SENSITIVE_DATA_KEY must be set in production (never fall back to JWT_SECRET).")

if SECRET_KEY.startswith("dev-insecure") or JWT_SECRET.startswith("dev-insecure"):  # noqa: F405
    raise RuntimeError("DJANGO_SECRET_KEY and JWT_SECRET must be set in production.")

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
