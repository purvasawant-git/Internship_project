from django.urls import path
from apps.live import views

urlpatterns = [
    path("v1/admin/live/drivers", views.LiveDriversView.as_view(), name="admin-live-drivers"),
    path(
        "v1/admin/live/drivers/<int:driver_id>/history",
        views.LiveDriverHistoryView.as_view(),
        name="admin-live-driver-history",
    ),
    path("v1/driver/live/ping", views.DriverLivePingView.as_view(), name="driver-live-ping"),
    path("v1/driver/live/pings/batch", views.DriverLivePingBatchView.as_view(), name="driver-live-ping-batch"),
]
