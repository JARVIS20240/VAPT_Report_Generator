from django.contrib import admin

from .models import Finding, FindingScreenshot


class FindingScreenshotInline(admin.TabularInline):
    model = FindingScreenshot
    extra = 0
    fields = ("order", "image", "caption")
    readonly_fields = ("created_at", "updated_at")


@admin.register(Finding)
class FindingAdmin(admin.ModelAdmin):
    list_display = ("serial_no", "name", "report", "severity", "status", "cvss_base", "cve_id")
    list_filter = ("report__project__client", "severity_override", "status")
    search_fields = ("name", "cve_id", "report__report_code")
    autocomplete_fields = ("report",)
    inlines = (FindingScreenshotInline,)
    readonly_fields = ("created_at", "updated_at")


@admin.register(FindingScreenshot)
class FindingScreenshotAdmin(admin.ModelAdmin):
    list_display = ("id", "finding", "order", "caption")
    list_filter = ("finding__report__project__client",)
    search_fields = ("caption", "finding__name")
    autocomplete_fields = ("finding",)
    readonly_fields = ("created_at", "updated_at")
