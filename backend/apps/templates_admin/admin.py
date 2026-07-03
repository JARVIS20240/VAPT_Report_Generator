from django.contrib import admin
from .models import ReportTemplate

@admin.register(ReportTemplate)
class ReportTemplateAdmin(admin.ModelAdmin):
    list_display = ("name", "is_default", "owner", "created_at", "updated_at")
    list_filter = ("is_default",)
    search_fields = ("name",)
