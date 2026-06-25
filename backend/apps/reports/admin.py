from django.contrib import admin

from .models import Report


@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    list_display = ("report_code", "title", "project", "status", "type", "submitter", "created_at")
    list_filter = ("status", "type", "project__client")
    search_fields = ("report_code", "title", "project__name")
    autocomplete_fields = ("project", "submitter")
    readonly_fields = ("created_at", "updated_at")
