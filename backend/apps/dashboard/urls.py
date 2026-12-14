from django.urls import path
from apps.dashboard import views

urlpatterns = [
    path("v1/admin/dashboard/analytics", views.AnalyticsDashboardView.as_view(), name="admin-dashboard-analytics"),
    path("v1/admin/dashboard/summary", views.AdminDashboardSummaryView.as_view(), name="admin-dashboard-summary"),
    path("v1/admin/dashboard/on-duty", views.AdminOnDutyView.as_view(), name="admin-dashboard-on-duty"),
]
