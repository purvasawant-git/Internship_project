from django.urls import path
from apps.attendance import config_views, holiday_views, matrix_views

urlpatterns = [
    path("v1/admin/attendance", matrix_views.AdminAttendanceOverviewView.as_view(), name="admin-attendance"),
    path("attendance", matrix_views.AdminAttendanceOverviewView.as_view(), name="admin-attendance-alias"),
    path("v1/admin/attendance/inspect", matrix_views.AdminAttendanceInspectView.as_view(), name="admin-attendance-inspect"),
    path("v1/admin/attendance/day", matrix_views.AdminAttendanceDayUpdateView.as_view(), name="admin-attendance-day"),
    path("attendance/day", matrix_views.AdminAttendanceDayUpdateView.as_view(), name="admin-attendance-day-alias"),
    path("v1/admin/attendance/days", matrix_views.AdminAttendanceBulkUpdateView.as_view(), name="admin-attendance-days"),
    path("attendance/days", matrix_views.AdminAttendanceBulkUpdateView.as_view(), name="admin-attendance-days-alias"),
    path("v1/admin/attendance/export", matrix_views.AdminAttendanceExportView.as_view(), name="admin-attendance-export"),
    path("attendance/export", matrix_views.AdminAttendanceExportView.as_view(), name="admin-attendance-export-alias"),
    path("v1/admin/attendance/who-is-in", matrix_views.AdminWhoIsInView.as_view(), name="admin-attendance-who-is-in"),
    path("v1/admin/attendance/auto-mark", matrix_views.AdminAutoMarkView.as_view(), name="admin-attendance-auto-mark"),
    path("attendance/auto-mark", matrix_views.AdminAutoMarkView.as_view(), name="admin-attendance-auto-mark-alias"),

    path("v1/admin/attendance-config", config_views.AdminAttendanceConfigView.as_view(), name="admin-attendance-config"),
    path("v1/admin/attendance-config/holidays", holiday_views.AdminHolidayListCreateView.as_view(), name="admin-attendance-holidays"),
    path("v1/admin/holidays/<int:holiday_id>", holiday_views.HolidayDetailView.as_view(), name="admin-holiday-detail"),
]
