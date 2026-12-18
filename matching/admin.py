from django.contrib import admin

from .models import ActivityLog, Claim, Handover, Match, Notification, Verification


@admin.register(Match)
class MatchAdmin(admin.ModelAdmin):
    list_display = ["__str__", "organization", "score", "data_completeness", "status", "algorithm_version", "created_at"]
    list_filter = ["status", "organization", "algorithm_version"]
    search_fields = ["lost_report__reference_number", "found_report__reference_number", "lost_report__title"]
    readonly_fields = ["score", "score_breakdown", "data_completeness", "algorithm_version", "created_at", "updated_at"]
    raw_id_fields = ["lost_report", "found_report"]
    list_per_page = 30


@admin.register(Claim)
class ClaimAdmin(admin.ModelAdmin):
    list_display = ["pk", "match", "claimant", "status", "submitted_at", "reviewed_by"]
    list_filter = ["status", "match__organization"]
    search_fields = ["claimant__username", "match__lost_report__reference_number"]
    readonly_fields = ["submitted_at", "found_report"]
    raw_id_fields = ["match"]


@admin.register(Verification)
class VerificationAdmin(admin.ModelAdmin):
    list_display = ["claim", "reviewer", "is_approved", "verified_at"]
    list_filter = ["is_approved"]
    readonly_fields = ["verified_at"]


@admin.register(Handover)
class HandoverAdmin(admin.ModelAdmin):
    list_display = ["found_report", "recipient_name", "handed_over_by", "received_by", "handover_datetime"]
    search_fields = ["found_report__reference_number", "recipient_name"]
    readonly_fields = ["created_at", "found_report"]


@admin.register(ActivityLog)
class ActivityLogAdmin(admin.ModelAdmin):
    list_display = ["created_at", "organization", "user", "action", "description"]
    list_filter = ["action", "organization"]
    search_fields = ["description", "user__username"]
    readonly_fields = [f.name for f in ActivityLog._meta.fields]
    list_per_page = 50

    def has_add_permission(self, request):
        return False  # the audit trail is written by the application only

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ["recipient", "organization", "title", "is_read", "created_at"]
    list_filter = ["is_read", "organization"]
    search_fields = ["recipient__username", "title"]
