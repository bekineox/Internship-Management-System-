from django.contrib import admin

from .models import Position


@admin.register(Position)
class PositionAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "company",
        "year",
        "semester",
        "slots",
        "status",
        "application_deadline",
    )
    list_filter = ("status", "year", "semester", "company__organization_type")
    search_fields = ("title", "company__name", "description", "requirements")
