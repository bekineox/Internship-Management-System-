from rest_framework import serializers

from apps.applications.serializers import (
    PositionSummarySerializer,
    StudentSummarySerializer,
)

from .models import Placement


class PlacementSerializer(serializers.ModelSerializer):
    """Read representation; student/position/company are derived through the application."""

    student = StudentSummarySerializer(source="application.student", read_only=True)
    position = PositionSummarySerializer(source="application.position", read_only=True)
    verified_by = serializers.PrimaryKeyRelatedField(read_only=True, allow_null=True)
    verified_by_name = serializers.SerializerMethodField()
    uil_endorsed_by = serializers.PrimaryKeyRelatedField(read_only=True, allow_null=True)
    uil_endorsed_by_name = serializers.SerializerMethodField()

    class Meta:
        model = Placement
        fields = [
            "id",
            "application",
            "student",
            "position",
            "status",
            "start_date",
            "end_date",
            "report_deadline",
            "absence_failure_triggered",
            "verified_by",
            "verified_by_name",
            "verified_at",
            "uil_endorsed_by",
            "uil_endorsed_by_name",
            "uil_endorsed_at",
            "cancelled_at",
            "cancellation_reason",
            "completed_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_verified_by_name(self, obj) -> str | None:
        return obj.verified_by.full_name if obj.verified_by_id else None

    def get_uil_endorsed_by_name(self, obj) -> str | None:
        return obj.uil_endorsed_by.full_name if obj.uil_endorsed_by_id else None


class PlacementCancelSerializer(serializers.Serializer):
    reason = serializers.CharField(required=True, allow_blank=False, max_length=2000)
