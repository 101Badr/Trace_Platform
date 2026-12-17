from django.urls import path

from . import views

app_name = "reports"

urlpatterns = [
    path("", views.report_list, name="list"),
    path("new/", views.report_create, name="create"),
    path("<int:pk>/", views.report_detail, name="detail"),
    path("<int:pk>/created/", views.report_success, name="success"),
    path("<int:pk>/edit/", views.report_update, name="update"),
    path("<int:pk>/delete/", views.report_delete, name="delete"),
    path("<int:pk>/qr/", views.report_qr, name="qr"),
    path("images/<int:pk>/", views.report_image, name="image"),
    path("images/<int:pk>/delete/", views.report_image_delete, name="image_delete"),
    path("inventory/", views.inventory, name="inventory"),
    path("categories/", views.category_list, name="categories"),
    path("categories/new/", views.category_create, name="category_create"),
    path("categories/<int:pk>/edit/", views.category_update, name="category_update"),
    path("categories/<int:pk>/delete/", views.category_delete, name="category_delete"),
    path("locations/", views.location_list, name="locations"),
    path("locations/new/", views.location_create, name="location_create"),
    path("locations/<int:pk>/edit/", views.location_update, name="location_update"),
    path("locations/<int:pk>/delete/", views.location_delete, name="location_delete"),
]
