from django.urls import path

from . import views

app_name = "matching"

urlpatterns = [
    path("", views.match_list, name="list"),
    path("<int:pk>/", views.match_compare, name="compare"),
    path("<int:pk>/action/<slug:action>/", views.match_action, name="action"),
    path("<int:match_pk>/claim/", views.claim_create, name="claim_create"),
    path("claims/", views.claim_list, name="claims"),
    path("claims/<int:pk>/", views.claim_detail, name="claim_detail"),
    path("claims/<int:pk>/edit/", views.claim_update, name="claim_update"),
    path("claims/<int:pk>/decide/", views.claim_decide, name="claim_decide"),
    path("claims/<int:pk>/handover/", views.handover_create, name="handover_create"),
    path("claims/<int:pk>/proof/", views.claim_proof, name="claim_proof"),
    path("notifications/", views.notification_list, name="notifications"),
    path("notifications/<int:pk>/read/", views.notification_read, name="notification_read"),
    path("notifications/read-all/", views.notification_read_all, name="notification_read_all"),
    path("activity/", views.activity_log, name="activity"),
    path("analytics/", views.analytics_view, name="analytics"),
    path("analytics/export.csv", views.analytics_export, name="analytics_export"),
]
