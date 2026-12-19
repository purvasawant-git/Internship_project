from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularRedocView, SpectacularSwaggerView
from apps.core import views as core_views

urlpatterns = [
    path("", core_views.root_status, name="root-status"),
    path("health", core_views.health_check, name="health-check"),
    path("v1/heartbeat", core_views.heartbeat, name="v1-heartbeat"),
    path("v1/auth/heartbeat", core_views.heartbeat, name="v1-auth-heartbeat"),
    path("v1/config/app", core_views.app_config, name="v1-config-app"),
    # Modular app routes
    path("", include("apps.accounts.urls")),
    path("", include("apps.categories.urls")),
    path("", include("apps.drivers.urls")),
    path("", include("apps.shifts.urls")),
    path("", include("apps.chauffeur_management.attendance.urls")),
    path("", include("apps.chauffeur_management.leave.urls")),
    path("", include("apps.chauffeur_management.admin_tools.urls")),
    path("", include("apps.live.urls")),
    path("", include("apps.dashboard.urls")),
    path("", include("apps.payroll_inputs.urls")),
    path("", include("apps.payroll_processing.urls")),
    path("", include("apps.payroll_published.urls")),
    path("", include("apps.audit.urls")),
    # OpenAPI / Swagger / ReDoc
    path("schema", SpectacularAPIView.as_view(), name="schema"),
    path("docs", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("redoc", SpectacularRedocView.as_view(url_name="schema"), name="redoc"),
]
