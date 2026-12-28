from django.urls import path
from apps.chauffeur_management.leave import driver_views, views

urlpatterns = [
    path("v1/driver/leaves", driver_views.DriverLeaveListCreateView.as_view(), name="driver-leaves"),
    path("v1/admin/leaves/types", views.LeaveTypesView.as_view(), name="admin-leaves-types"),
    path("v1/admin/leaves/calendar", views.LeaveCalendarView.as_view(), name="admin-leaves-calendar"),
    path("v1/admin/leaves/calendar/<int:leave_id>", views.LeaveDetailView.as_view(), name="admin-leaves-detail"),
    path("v1/admin/leaves/employee", views.EmployeeLeaveLedgerView.as_view(), name="admin-leaves-employee"),
    path("v1/admin/leaves/grant", views.LeaveGrantBatchView.as_view(), name="admin-leaves-grant"),
]
