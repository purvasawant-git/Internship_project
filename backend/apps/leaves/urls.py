from django.urls import path
from apps.leaves import views

urlpatterns = [
    path("v1/admin/leaves/calendar", views.LeaveCalendarView.as_view(), name="admin-leaves-calendar"),
    path("v1/admin/leaves/employee/<int:driver_id>", views.EmployeeLeaveSummaryView.as_view(), name="admin-leaves-employee"),
    path("v1/admin/leaves/grant", views.LeaveGrantBatchView.as_view(), name="admin-leaves-grant"),
    path("v1/admin/attendance-config/leaves", views.AdminLeaveListCreateView.as_view(), name="admin-attendance-leaves"),
]
