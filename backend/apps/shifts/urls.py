from django.urls import path
from apps.shifts import admin_views, driver_views, export_views

urlpatterns = [
    # Driver mobile endpoints
    path("v1/attendance/today", driver_views.DriverTodayAttendanceView.as_view(), name="driver-attendance-today"),
    path("v1/attendance/punch-in", driver_views.DriverPunchInView.as_view(), name="driver-punch-in"),
    path("v1/attendance/punch-out", driver_views.DriverPunchOutView.as_view(), name="driver-punch-out"),
    path("v1/attendance/cancel-punch", driver_views.DriverCancelPunchView.as_view(), name="driver-cancel-punch"),
    path("v1/attendance/history", driver_views.DriverShiftHistoryView.as_view(), name="driver-attendance-history"),

    # Admin shifts endpoints
    path("v1/admin/shifts/auto-close-stale", admin_views.AdminAutoCloseStaleView.as_view(), name="admin-shifts-auto-close"),
    path("v1/admin/shifts", admin_views.AdminShiftsListCreateView.as_view(), name="admin-shifts"),
    path("v1/admin/shifts/<int:shift_id>", admin_views.AdminShiftDetailView.as_view(), name="admin-shift-detail"),
    path("v1/admin/reports/attendance.csv", export_views.AdminShiftsCsvExportView.as_view(), name="admin-shifts-csv"),
]
