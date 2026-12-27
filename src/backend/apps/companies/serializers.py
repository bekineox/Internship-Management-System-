from rest_framework import serializers

from .models import Company


class CompanySerializer(serializers.ModelSerializer):
    class Meta:
        model = Company
        fields = [
            "id",
            "name",
            "industry",
            "location",
            "contact_person",
            "contact_email",
            "contact_phone",
            "organization_type",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]
        # Case-insensitive uniqueness is enforced in services with consistent errors.
        validators = []
