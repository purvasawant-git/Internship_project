from django.urls import path
from apps.chauffeur_management.admin_tools import config_views, holiday_views

urlpatterns = [
    path("v1/admin/attendance-config", config_views.AdminAttendanceConfigView.as_view(), name="admin-attendance-config"),
    path("v1/admin/leave-config", config_views.AdminLeavePolicyView.as_view(), name="admin-leave-config"),
    path("v1/admin/attendance-config/holidays", holiday_views.AdminHolidayListCreateView.as_view(), name="admin-attendance-holidays"),
    path("v1/admin/holidays/<int:holiday_id>", holiday_views.HolidayDetailView.as_view(), name="admin-holiday-detail"),
]
