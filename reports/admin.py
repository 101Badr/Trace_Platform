from django.contrib import admin

from .models import Category, Location, Report, ReportImage


class ReportImageInline(admin.TabularInline):
    model = ReportImage
    extra = 0
    readonly_fields = ["created_at"]


@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    list_display = ["reference_number", "title", "report_type", "status", "organization", "category", "location",
                    "event_datetime", "reporter", "is_demo"]
    list_filter = ["report_type", "status", "organization", "category__kind", "is_demo", "created_at"]
    search_fields = ["reference_number", "title", "description", "brand", "reporter__username"]
    readonly_fields = ["reference_number", "created_at", "updated_at"]
    autocomplete_fields = ["reporter"]
    date_hierarchy = "event_datetime"
    list_per_page = 30
    list_select_related = ["organization", "category", "location", "reporter"]
    inlines = [ReportImageInline]
    fieldsets = [
        ("البلاغ", {"fields": ["reference_number", "organization", "reporter", "report_type", "status"]}),
        ("العنصر", {"fields": ["title", "category", "brand", "color", "description", "distinguishing_marks"]}),
        ("المكان والزمان", {"fields": ["location", "location_details", "event_datetime"]}),
        ("سري — للتحقق فقط", {"fields": ["private_details"], "classes": ["collapse"]}),
        ("المخزن", {"fields": ["storage_location", "received_at"]}),
        ("النظام", {"fields": ["is_demo", "created_at", "updated_at"], "classes": ["collapse"]}),
    ]


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ["name", "kind", "icon", "organization", "is_active"]
    list_filter = ["kind", "is_active", "organization"]
    search_fields = ["name", "organization__name"]
    list_per_page = 50


@admin.register(Location)
class LocationAdmin(admin.ModelAdmin):
    list_display = ["name", "building", "floor", "organization", "is_storage", "is_active"]
    list_filter = ["organization", "is_storage", "is_active"]
    search_fields = ["name", "building", "organization__name"]
    list_per_page = 50
