from rest_framework import serializers

from apps.companies.models import Company

from .models import Position
from .selectors import reserved_slots_for


class CompanySummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = Company
        fields = ["id", "name", "industry", "location", "organization_type", "is_active"]
        read_only_fields = fields


class PositionSerializer(serializers.ModelSerializer):
    """Read representation of a position, including derived slot availability."""

    company = CompanySummarySerializer(read_only=True)
    created_by = serializers.PrimaryKeyRelatedField(read_only=True, allow_null=True)
    created_by_name = serializers.SerializerMethodField()
    reserved_slots = serializers.SerializerMethodField()
    available_slots = serializers.SerializerMethodField()

    class Meta:
        model = Position
        fields = [
            "id",
            "company",
            "title",
            "description",
            "requirements",
            "duration_weeks",
            "year",
            "semester",
            "slots",
            "reserved_slots",
            "available_slots",
            "status",
            "application_deadline",
            "created_by",
            "created_by_name",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_created_by_name(self, obj) -> str | None:
        return obj.created_by.full_name if obj.created_by_id else None

    def get_reserved_slots(self, obj) -> int:
        return reserved_slots_for(obj)

    def get_available_slots(self, obj) -> int:
        return max(obj.slots - reserved_slots_for(obj), 0)


class PositionWriteSerializer(serializers.ModelSerializer):
    company = serializers.PrimaryKeyRelatedField(queryset=Company.objects.all())

    class Meta:
        model = Position
        fields = [
            "company",
            "title",
            "description",
            "requirements",
            "duration_weeks",
            "year",
            "semester",
            "slots",
            "application_deadline",
        ]
        extra_kwargs = {
            "slots": {"required": False},
            "application_deadline": {"required": False, "allow_null": True},
        }
        validators = []


class PositionUpdateSerializer(serializers.ModelSerializer):
    """Editable fields only; company and status cannot be changed through PATCH."""

    class Meta:
        model = Position
        fields = [
            "title",
            "description",
            "requirements",
            "duration_weeks",
            "year",
            "semester",
            "slots",
            "application_deadline",
        ]
        extra_kwargs = {
            "application_deadline": {"required": False, "allow_null": True},
        }
        validators = []
