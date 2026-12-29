from django.utils import timezone
from rest_framework import serializers

from apps.applications.serializers import (
    PositionSummarySerializer,
    StudentSummarySerializer,
)

from .models import Defense


class DefenseSerializer(serializers.ModelSerializer):
    """Read representation of one defense attempt."""

    student = StudentSummarySerializer(source="placement.application.student", read_only=True)
    position = PositionSummarySerializer(source="placement.application.position", read_only=True)
    placement_status = serializers.CharField(source="placement.status", read_only=True)
    scheduled_by_name = serializers.SerializerMethodField()
    scheduled_local_at = serializers.SerializerMethodField()

    class Meta:
        model = Defense
        fields = [
            "id",
            "placement",
            "placement_status",
            "student",
            "position",
            "scheduled_at",
            "scheduled_local_at",
            "venue",
            "status",
            "outcome",
            "notes",
            "scheduled_by",
            "scheduled_by_name",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_scheduled_by_name(self, obj) -> str | None:
        return obj.scheduled_by.full_name if obj.scheduled_by_id else None

    def get_scheduled_local_at(self, obj) -> str:
        return timezone.localtime(obj.scheduled_at).isoformat()


class DefenseScheduleSerializer(serializers.Serializer):
    scheduled_at = serializers.DateTimeField()
    venue = serializers.CharField(max_length=200)
    notes = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=5000,
        default="",
    )


class DefenseCompleteSerializer(serializers.Serializer):
    outcome = serializers.ChoiceField(choices=Defense.Outcome.choices)
    notes = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=5000,
    )


class DefenseCancelSerializer(serializers.Serializer):
    reason = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=2000,
        default="",
    )
