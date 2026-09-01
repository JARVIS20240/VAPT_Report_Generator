from django.contrib import admin

from .models import AICall


@admin.register(AICall)
class AICallAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "actor",
        "feature",
        "provider",
        "model",
        "succeeded",
        "accepted",
        "latency_ms",
        "ts",
    )
    list_filter = ("feature", "provider", "succeeded", "accepted")
    search_fields = ("model", "input_hash", "error_message")
    readonly_fields = ("ts",)
