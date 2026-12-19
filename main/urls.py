from django.urls import path

from . import views

app_name = "main"

urlpatterns = [
    path("", views.landing, name="landing"),
    path("privacy/", views.privacy, name="privacy"),
    path("terms/", views.terms, name="terms"),
    path("ui/", views.ui_showcase, name="ui_showcase"),
]
