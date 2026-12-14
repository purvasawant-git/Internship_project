from django.urls import path
from apps.drivers import admin_views, auth_views, export_views

urlpatterns = [
    # Driver mobile auth endpoints
    path("v1/auth/login", auth_views.DriverLoginView.as_view(), name="driver-login"),
    path("v1/auth/refresh", auth_views.DriverRefreshView.as_view(), name="driver-refresh"),
    path("v1/auth/logout", auth_views.DriverLogoutView.as_view(), name="driver-logout"),
    path("v1/auth/me", auth_views.DriverMeView.as_view(), name="driver-me"),
    path("v1/me", auth_views.DriverMeView.as_view(), name="driver-me-alias"),
    path("v1/auth/verify-password", auth_views.DriverVerifyPasswordView.as_view(), name="driver-verify-pw"),
    path("v1/auth/change-password", auth_views.DriverChangePasswordView.as_view(), name="driver-change-pw"),
    path("v1/auth/first-login-password", auth_views.DriverFirstLoginPasswordView.as_view(), name="driver-first-pw"),
    path("v1/auth/reset-password", auth_views.DriverResetPasswordView.as_view(), name="driver-reset-pw"),
    path("v1/auth/profile-setup", auth_views.DriverProfileSetupView.as_view(), name="driver-profile-setup"),
    path("v1/auth/default-category", auth_views.DriverDefaultCategoryView.as_view(), name="driver-default-cat"),

    # Admin driver management endpoints
    path("v1/admin/drivers/export", export_views.AdminDriverExportView.as_view(), name="admin-drivers-export"),
    path("v1/admin/drivers", admin_views.AdminDriverListCreateView.as_view(), name="admin-drivers"),
    path("v1/admin/drivers/<int:driver_id>", admin_views.AdminDriverDetailView.as_view(), name="admin-driver-detail"),
    path("v1/admin/drivers/<int:driver_id>/activate", admin_views.AdminDriverStatusActionView.as_view(action_type="activate"), name="admin-driver-activate"),
    path("v1/admin/drivers/<int:driver_id>/deactivate", admin_views.AdminDriverStatusActionView.as_view(action_type="deactivate"), name="admin-driver-deactivate"),
    path("v1/admin/drivers/<int:driver_id>/reset-password", admin_views.AdminDriverStatusActionView.as_view(action_type="reset_password"), name="admin-driver-reset-pw"),
]
