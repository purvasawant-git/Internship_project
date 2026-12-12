from django.urls import path
from apps.categories import views

urlpatterns = [
    path("v1/categories", views.PublicCategoryListView.as_view(), name="public-categories"),
    path("v1/admin/categories/export", views.AdminCategoryExportView.as_view(), name="admin-categories-export"),
    path("v1/admin/categories", views.AdminCategoryListCreateView.as_view(), name="admin-categories"),
    path("v1/admin/categories/<int:category_id>", views.AdminCategoryDetailView.as_view(), name="admin-category-detail"),
]
