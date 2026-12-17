from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import Invitation, Membership, Organization, UserProfile

User = get_user_model()


class MembershipInline(admin.TabularInline):
    model = Membership
    extra = 0
    autocomplete_fields = ["user"]
    fields = ["user", "role", "is_active", "created_at"]
    readonly_fields = ["created_at"]


@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):
    list_display = ["name", "organization_type", "member_count", "join_code", "allow_member_join", "is_demo",
                    "is_active", "created_at"]
    list_filter = ["organization_type", "is_active", "is_demo", "allow_member_join"]
    search_fields = ["name", "slug", "email", "phone"]
    readonly_fields = ["slug", "created_at", "updated_at"]
    list_per_page = 25
    inlines = [MembershipInline]
    fieldsets = [
        ("المؤسسة", {"fields": ["name", "slug", "organization_type", "logo", "is_active", "is_demo"]}),
        ("التواصل", {"fields": ["email", "phone", "address"]}),
        ("الانضمام", {"fields": ["join_code", "allow_member_join"]}),
        ("التواريخ", {"fields": ["created_at", "updated_at"], "classes": ["collapse"]}),
    ]

    @admin.display(description="الأعضاء")
    def member_count(self, obj):
        return obj.memberships.filter(is_active=True).count()


@admin.register(Membership)
class MembershipAdmin(admin.ModelAdmin):
    list_display = ["user", "organization", "role", "is_active", "created_at"]
    list_filter = ["role", "is_active", "organization"]
    search_fields = ["user__username", "user__email", "organization__name"]
    autocomplete_fields = ["user", "organization"]
    list_per_page = 50


@admin.register(Invitation)
class InvitationAdmin(admin.ModelAdmin):
    list_display = ["organization", "role", "email", "created_by", "accepted_by", "expires_at", "created_at"]
    list_filter = ["role", "organization"]
    search_fields = ["email", "organization__name"]
    readonly_fields = ["token", "accepted_by", "accepted_at", "created_at"]


class ProfileInline(admin.StackedInline):
    model = UserProfile
    can_delete = False
    fields = ["phone", "avatar", "active_organization"]


admin.site.unregister(User)


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    """Django's user admin + profile and memberships, to demo groups & individual permissions."""

    inlines = [ProfileInline]
    list_display = ["username", "email", "first_name", "last_name", "role_groups", "is_staff", "is_superuser",
                    "is_active"]
    list_filter = ["is_staff", "is_superuser", "is_active", "groups"]

    @admin.display(description="المجموعات")
    def role_groups(self, obj):
        return "، ".join(obj.groups.values_list("name", flat=True)) or "—"
