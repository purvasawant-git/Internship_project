from django.urls import path
from apps.shifts import views

urlpatterns = [
    # Driver mobile endpoints (100% parity with FastAPI)
    path("v1/attendance/today", views.DriverTodayAttendanceView.as_view(), name="driver-attendance-today"),
    path("v1/attendance/punch-in", views.DriverPunchInView.as_view(), name="driver-punch-in"),
    path("v1/attendance/punch-out", views.DriverPunchOutView.as_view(), name="driver-punch-out"),
    path("v1/attendance/cancel-punch", views.DriverCancelPunchView.as_view(), name="driver-cancel-punch"),
    path("v1/attendance/history", views.DriverShiftHistoryView.as_view(), name="driver-attendance-history"),

    # Admin dashboard & shifts endpoints
    path("v1/admin/dashboard/summary", views.AdminDashboardSummaryView.as_view(), name="admin-dashboard-summary"),
    path("v1/admin/dashboard/on-duty", views.AdminOnDutyView.as_view(), name="admin-dashboard-on-duty"),
    path("v1/admin/shifts/auto-close-stale", views.AdminAutoCloseStaleView.as_view(), name="admin-shifts-auto-close"),
    path("v1/admin/shifts", views.AdminShiftsListCreateView.as_view(), name="admin-shifts"),
    path("v1/admin/shifts/<int:shift_id>", views.AdminShiftDetailView.as_view(), name="admin-shift-detail"),
    path("v1/admin/reports/attendance.csv", views.AdminShiftsCsvExportView.as_view(), name="admin-shifts-csv"),
]
