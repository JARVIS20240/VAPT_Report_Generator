from django.contrib import admin

from .models import Client, Project


@admin.register(Client)
class ClientAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "contact_email", "created_at")
    search_fields = ("name", "code", "contact_email")


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ("name", "client", "lead", "start_date", "end_date")
    list_filter = ("client", "lead")
    search_fields = ("name", "client__name", "lead__email")
    autocomplete_fields = ("client", "lead", "members")
    filter_horizontal = ("members",)
