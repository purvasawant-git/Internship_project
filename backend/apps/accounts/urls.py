from django.urls import path
from apps.accounts import views

urlpatterns = [
    path("v1/admin/auth/login", views.AdminLoginView.as_view(), name="admin-login"),
    path("v1/admin/auth/refresh", views.AdminRefreshView.as_view(), name="admin-refresh"),
    path("v1/admin/auth/logout", views.AdminLogoutView.as_view(), name="admin-logout"),
    path("v1/admin/auth/logout-all", views.AdminLogoutAllView.as_view(), name="admin-logout-all"),
    path("v1/admin/auth/change-password", views.AdminChangePasswordView.as_view(), name="admin-change-pw"),
    path("v1/admin/auth/me", views.AdminMeView.as_view(), name="admin-me"),

    path("v1/admin/branches", views.BranchListCreateView.as_view(), name="admin-branches"),
    path("v1/admin/branches/<int:branch_id>", views.BranchDetailView.as_view(), name="admin-branch-detail"),

    path("v1/admin/roles", views.RoleListView.as_view(), name="admin-roles"),
    path("v1/admin/permissions", views.PermissionListView.as_view(), name="admin-permissions"),

    path("v1/admin/admins/export", views.AdminExportView.as_view(), name="admin-export"),
    path("v1/admin/admins/transfer-ownership", views.TransferOwnershipView.as_view(), name="admin-transfer-ownership"),
    path("v1/admin/admins", views.AdminListCreateView.as_view(), name="admin-list"),
    path("v1/admin/admins/<int:admin_id>", views.AdminDetailView.as_view(), name="admin-detail"),
    path("v1/admin/admins/<int:admin_id>/deactivate", views.AdminStatusActionView.as_view(action_type="deactivate"), name="admin-deactivate"),
    path("v1/admin/admins/<int:admin_id>/activate", views.AdminStatusActionView.as_view(action_type="activate"), name="admin-activate"),
    path("v1/admin/admins/<int:admin_id>/reset-password", views.AdminStatusActionView.as_view(action_type="reset_password"), name="admin-reset-pw"),
]
