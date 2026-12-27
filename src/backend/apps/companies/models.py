from django.db import models
from django.db.models.functions import Lower

from apps.common.models import TimeStampedModel


class Company(TimeStampedModel):
    class OrganizationType(models.TextChoices):
        PRIVATE = "PRIVATE", "Private"
        GOVERNMENT = "GOVERNMENT", "Government"
        NGO = "NGO", "NGO"
        OTHER = "OTHER", "Other"

    name = models.CharField(max_length=200)
    industry = models.CharField(max_length=100)
    location = models.CharField(max_length=255)
    contact_person = models.CharField(max_length=150)
    contact_email = models.EmailField()
    contact_phone = models.CharField(max_length=30)
    organization_type = models.CharField(
        max_length=20,
        choices=OrganizationType.choices,
        default=OrganizationType.OTHER,
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                Lower("name"),
                name="unique_company_name_case_insensitive",
            ),
        ]
        indexes = [
            models.Index(fields=["is_active", "industry"], name="company_active_industry_idx"),
            models.Index(fields=["is_active", "location"], name="company_active_location_idx"),
        ]

    def __str__(self):
        return self.name
