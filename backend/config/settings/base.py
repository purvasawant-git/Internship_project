import os
from datetime import timedelta
from pathlib import Path
from celery.schedules import crontab
from dotenv import load_dotenv
import dj_database_url

BASE_DIR = Path(__file__).resolve().parent.parent.parent
load_dotenv(BASE_DIR / ".env")

SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "dev-insecure-django-secret-change-me")
DEBUG = os.getenv("DEBUG", "False").lower() in ("1", "true", "yes")
ENABLE_DJANGO_ADMIN = os.getenv("ENABLE_DJANGO_ADMIN", "False").lower() in ("1", "true", "yes")
ALLOWED_HOSTS = [h.strip() for h in os.getenv("ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if h.strip()]

# Keep exact API URL parity (e.g. /v1/attendance/today without trailing slash)
APPEND_SLASH = False

INSTALLED_APPS = [
    *([ "django.contrib.admin" ] if ENABLE_DJANGO_ADMIN else []),
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Third-party
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "drf_spectacular",
    "corsheaders",
    # Local modular apps
    "apps.core",
    "apps.accounts",
    "apps.categories",
    "apps.drivers",
    "apps.shifts",
    "apps.chauffeur_management.attendance",
    "apps.chauffeur_management.leave",
    "apps.live",
    "apps.dashboard",
    "apps.payroll_inputs",
    "apps.payroll_processing",
    "apps.payroll_published",
    "apps.audit",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

AUTH_USER_MODEL = "accounts.User"

PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.BCryptSHA256PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]

# Database (PostgreSQL 16)
_default_db_url = os.getenv("DATABASE_URL", f"sqlite:///{BASE_DIR / 'db.sqlite3'}")
_conn_max_age = int(os.getenv("DB_CONN_MAX_AGE", "60"))

DATABASES = {
    "default": dj_database_url.parse(_default_db_url, conn_max_age=_conn_max_age, conn_health_checks=True)
}

_replica_url = os.getenv("READ_REPLICA_URL", "").strip()
if _replica_url:
    DATABASES["replica"] = dj_database_url.parse(_replica_url, conn_max_age=_conn_max_age, conn_health_checks=True)
    DATABASE_ROUTERS = ["config.db_router.ReadReplicaRouter"]

# Redis Cache (falls back to LocMemCache if REDIS_URL is unset in local dev)
_redis_url = os.getenv("REDIS_URL", "").strip()
if _redis_url:
    CACHES = {
        "default": {
            "BACKEND": "django_redis.cache.RedisCache",
            "LOCATION": _redis_url,
            "OPTIONS": {
                "CLIENT_CLASS": "django_redis.client.DefaultClient",
                "IGNORE_EXCEPTIONS": True,
                "SOCKET_CONNECT_TIMEOUT": float(os.getenv("REDIS_SOCKET_CONNECT_TIMEOUT", "0.5")),
                "SOCKET_TIMEOUT": float(os.getenv("REDIS_SOCKET_TIMEOUT", "0.5")),
            },
        }
    }
else:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "autoriders-local",
        }
    }

# Celery
CELERY_BROKER_URL = os.getenv("CELERY_BROKER_URL", _redis_url or "redis://127.0.0.1:6379/1")
CELERY_RESULT_BACKEND = os.getenv("CELERY_RESULT_BACKEND", _redis_url or "redis://127.0.0.1:6379/2")
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_TIMEZONE = "Asia/Kolkata"
CELERY_BROKER_TRANSPORT_OPTIONS = {
    "socket_connect_timeout": 1,
    "socket_timeout": 1,
    "retry_on_timeout": False,
    "max_retries": 1,
}
CELERY_TASK_PUBLISH_RETRY_POLICY = {
    "max_retries": 1,
    "interval_start": 0,
    "interval_step": 0.2,
    "interval_max": 0.2,
}
CELERY_BEAT_SCHEDULE = {
    "auto-close-stale-shifts": {
        "task": "shifts.auto_close_stale_shifts",
        "schedule": crontab(minute="*/15"),
    },
    "replay-pending-outbox-events": {
        "task": "core.replay_pending_outbox_events",
        "schedule": crontab(minute="*/5"),
    },
    "reconcile-recent-attendance": {
        "task": "shifts.reconcile_recent_attendance",
        "schedule": crontab(minute="*/10"),
    },
}

# Internationalization & Timezone
LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Kolkata"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Explicit CORS (never allow wildcard with credentials)
CORS_ALLOW_CREDENTIALS = True
CORS_ALLOWED_ORIGINS = [
    o.strip()
    for o in os.getenv(
        "CORS_ALLOWED_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,http://localhost:5175,http://localhost:5176",
    ).split(",")
    if o.strip()
]

# Django REST Framework
REST_FRAMEWORK = {
    "DEFAULT_RENDERER_CLASSES": [
        "apps.core.renderers.ORJSONRenderer",
    ],
    "DEFAULT_PARSER_CLASSES": [
        "rest_framework.parsers.JSONParser",
    ],
    "EXCEPTION_HANDLER": "apps.core.exceptions.drf_flat_detail_exception_handler",
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_THROTTLE_RATES": {
        "login": "10/min",
        "anon": "60/min",
        "user": "300/min",
    },
    "UNAUTHENTICATED_USER": None,
}

# OpenAPI / Swagger UI (/docs and /redoc parity with FastAPI)
SPECTACULAR_SETTINGS = {
    "TITLE": "AutoRiders Driver Attendance & Payroll API",
    "DESCRIPTION": "Django REST API migrated from FastAPI with 100% endpoint parity.",
    "VERSION": "2.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
}

# Security, JWT & Encryption (strictly decoupled keys)
JWT_SECRET = os.getenv("JWT_SECRET", "dev-insecure-jwt-secret-change-me")
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
SENSITIVE_DATA_KEY = os.getenv("SENSITIVE_DATA_KEY", "")
DRIVER_TOKEN_DAYS = int(os.getenv("DRIVER_TOKEN_DAYS", "30"))
ADMIN_TOKEN_HOURS = int(os.getenv("ADMIN_TOKEN_HOURS", "8"))

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=int(os.getenv("JWT_ACCESS_MINUTES", "10"))),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=int(os.getenv("JWT_REFRESH_DAYS", "7"))),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": True,
    "SIGNING_KEY": JWT_SECRET,
    "ALGORITHM": JWT_ALGORITHM,
}

# MongoDB (flexible configs, audits, OCR, time series)
MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017")
MONGO_DB_NAME = os.getenv("MONGO_DB_NAME", "autoriders")

# App Config (/v1/config/app parity)
APP_HEARTBEAT_SECONDS = max(10, min(300, int(os.getenv("APP_HEARTBEAT_SECONDS", "30"))))
APP_SYNC_SECONDS = max(10, min(300, int(os.getenv("APP_SYNC_SECONDS", "60"))))
GPS_ACCURACY_LIMIT_M = float(os.getenv("GPS_ACCURACY_LIMIT_M", "50.0"))
