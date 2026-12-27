from django.contrib import admin

from .models import Company


@admin.register(Company)
class CompanyAdmin(admin.ModelAdmin):
    list_display = ("name", "industry", "location", "organization_type", "is_active")
    list_filter = ("organization_type", "is_active")
    search_fields = ("name", "industry", "location")
