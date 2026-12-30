import socket
from urllib.parse import urlparse

from .base import *  # noqa: F401, F403

DEBUG = True
ENABLE_DJANGO_ADMIN = True
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True

for _host in ("test.autoriders.download", ".autoriders.download"):
    if _host not in ALLOWED_HOSTS:
        ALLOWED_HOSTS.append(_host)

CSRF_TRUSTED_ORIGINS = [
    "https://test.autoriders.download",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]

# In local dev, fall back to LocMemCache if Redis isn't running so login doesn't stall 2s per cache call.
if CACHES["default"]["BACKEND"] == "django_redis.cache.RedisCache":
    _parsed = urlparse(CACHES["default"]["LOCATION"])
    try:
        with socket.create_connection((_parsed.hostname or "127.0.0.1", _parsed.port or 6379), timeout=0.15):
            pass
    except OSError:
        CACHES = {
            "default": {
                "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
                "LOCATION": "autoriders-local",
            }
        }
    else:
        CACHES["default"]["OPTIONS"]["SOCKET_CONNECT_TIMEOUT"] = 0.25
        CACHES["default"]["OPTIONS"]["SOCKET_TIMEOUT"] = 0.5
