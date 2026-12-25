from django.urls import path
from apps.chauffeur_management.attendance import who_is_in_views, attendance_views, overtime_views

urlpatterns = [
    # 1. Who Is In
    path("v1/admin/attendance/who-is-in", who_is_in_views.AdminWhoIsInView.as_view(), name="admin-attendance-who-is-in"),

    # 2. Attendance Overview & Overrides
    path("v1/admin/attendance", attendance_views.AdminAttendanceOverviewView.as_view(), name="admin-attendance"),
    path("attendance", attendance_views.AdminAttendanceOverviewView.as_view(), name="admin-attendance-alias"),
    path("v1/admin/attendance/inspect", attendance_views.AdminAttendanceInspectView.as_view(), name="admin-attendance-inspect"),
    path("v1/admin/attendance/day", attendance_views.AdminAttendanceDayUpdateView.as_view(), name="admin-attendance-day"),
    path("v1/admin/attendance/resolve-flag", attendance_views.AdminAttendanceFlagResolveView.as_view(), name="admin-attendance-resolve-flag"),
    path("attendance/day", attendance_views.AdminAttendanceDayUpdateView.as_view(), name="admin-attendance-day-alias"),
    path("v1/admin/attendance/days", attendance_views.AdminAttendanceBulkUpdateView.as_view(), name="admin-attendance-days"),
    path("attendance/days", attendance_views.AdminAttendanceBulkUpdateView.as_view(), name="admin-attendance-days-alias"),
    path("v1/admin/attendance/export", attendance_views.AdminAttendanceExportView.as_view(), name="admin-attendance-export"),
    path("attendance/export", attendance_views.AdminAttendanceExportView.as_view(), name="admin-attendance-export-alias"),
    path("v1/admin/attendance/auto-mark", attendance_views.AdminAutoMarkView.as_view(), name="admin-attendance-auto-mark"),
    path("attendance/auto-mark", attendance_views.AdminAutoMarkView.as_view(), name="admin-attendance-auto-mark-alias"),

    # 3. Overtime
    path("v1/admin/attendance/overtime", overtime_views.AdminOvertimeListView.as_view(), name="admin-attendance-overtime"),
    path("v1/admin/attendance/overtime/export", overtime_views.AdminOvertimeExportView.as_view(), name="admin-attendance-overtime-export"),
]
