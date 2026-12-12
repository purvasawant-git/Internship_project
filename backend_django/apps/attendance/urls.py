from django.urls import path
from apps.attendance import views

urlpatterns = [
    path("v1/admin/attendance", views.AdminAttendanceOverviewView.as_view(), name="admin-attendance"),
    path("attendance", views.AdminAttendanceOverviewView.as_view(), name="admin-attendance-alias"),
    path("v1/admin/attendance/inspect", views.AdminAttendanceInspectView.as_view(), name="admin-attendance-inspect"),
    path("v1/admin/attendance/day", views.AdminAttendanceDayUpdateView.as_view(), name="admin-attendance-day"),
    path("attendance/day", views.AdminAttendanceDayUpdateView.as_view(), name="admin-attendance-day-alias"),
    path("v1/admin/attendance/days", views.AdminAttendanceBulkUpdateView.as_view(), name="admin-attendance-days"),
    path("attendance/days", views.AdminAttendanceBulkUpdateView.as_view(), name="admin-attendance-days-alias"),
    path("v1/admin/attendance/export", views.AdminAttendanceExportView.as_view(), name="admin-attendance-export"),
    path("attendance/export", views.AdminAttendanceExportView.as_view(), name="admin-attendance-export-alias"),
    path("v1/admin/attendance/who-is-in", views.AdminWhoIsInView.as_view(), name="admin-attendance-who-is-in"),
    path("v1/admin/attendance/auto-mark", views.AdminAutoMarkView.as_view(), name="admin-attendance-auto-mark"),
    path("attendance/auto-mark", views.AdminAutoMarkView.as_view(), name="admin-attendance-auto-mark-alias"),

    path("v1/admin/attendance-config", views.AdminAttendanceConfigView.as_view(), name="admin-attendance-config"),
    path("v1/admin/attendance-config/holidays", views.AdminHolidayListCreateView.as_view(), name="admin-attendance-holidays"),
    path("v1/admin/attendance-config/leaves", views.AdminLeaveListCreateView.as_view(), name="admin-attendance-leaves"),
]
