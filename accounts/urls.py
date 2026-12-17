from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("accounts/login/", views.login_view, name="login"),
    path("accounts/logout/", views.logout_view, name="logout"),
    path("accounts/register/", views.register, name="register"),
    path("accounts/password/", views.password_change, name="password_change"),
    path("accounts/profile/", views.profile, name="profile"),
    path("accounts/avatar/<int:user_id>/", views.avatar, name="avatar"),
    path("onboarding/", views.onboarding, name="onboarding"),
    path("onboarding/create/", views.organization_create, name="organization_create"),
    path("onboarding/join/", views.join_organization, name="join_organization"),
    path("invite/<str:token>/", views.accept_invitation, name="accept_invitation"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("organization/switch/", views.switch_organization, name="switch_organization"),
    path("organization/settings/", views.organization_settings, name="organization_settings"),
    path("organization/logo/<int:pk>/", views.organization_logo, name="organization_logo"),
    path("organization/join-code/", views.regenerate_join_code, name="regenerate_join_code"),
    path("organization/members/", views.member_list, name="members"),
    path("organization/members/<int:pk>/", views.member_update, name="member_update"),
    path("organization/members/<int:pk>/remove/", views.member_remove, name="member_remove"),
    path("organization/invitations/new/", views.invitation_create, name="invitation_create"),
    path("organization/invitations/<int:pk>/revoke/", views.invitation_revoke, name="invitation_revoke"),
]
