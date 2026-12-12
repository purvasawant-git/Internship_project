from django.urls import path
from apps.live import views

urlpatterns = [
    path("v1/admin/live/drivers", views.LiveDriversView.as_view(), name="admin-live-drivers"),
]
