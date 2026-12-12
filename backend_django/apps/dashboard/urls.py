from django.urls import path
from apps.dashboard import views

urlpatterns = [
    path("v1/admin/dashboard/analytics", views.AnalyticsDashboardView.as_view(), name="admin-dashboard-analytics"),
]
