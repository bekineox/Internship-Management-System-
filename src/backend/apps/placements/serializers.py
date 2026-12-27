from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.applications.serializers import (
    PositionSummarySerializer,
    StudentSummarySerializer,
)

from .models import AdvisorAssignment, Placement


class AdvisorAssignmentSerializer(serializers.ModelSerializer):
    """Advisor assignment history row with advisor user/department summaries."""

    advisor_user_id = serializers.IntegerField(source="advisor.user_id", read_only=True)
    advisor_name = serializers.CharField(source="advisor.user.full_name", read_only=True)
    advisor_department = serializers.CharField(source="advisor.department.code", read_only=True)
    assigned_by_name = serializers.SerializerMethodField()

    class Meta:
        model = AdvisorAssignment
        fields = [
            "id",
            "placement",
            "advisor",
            "advisor_user_id",
            "advisor_name",
            "advisor_department",
            "assigned_by",
            "assigned_by_name",
            "assigned_at",
            "ended_at",
            "is_active",
            "change_reason",
        ]
        read_only_fields = fields

    def get_assigned_by_name(self, obj) -> str | None:
        return obj.assigned_by.full_name if obj.assigned_by_id else None


class PlacementSerializer(serializers.ModelSerializer):
    """Read representation; student/position/company are derived through the application."""

    student = StudentSummarySerializer(source="application.student", read_only=True)
    position = PositionSummarySerializer(source="application.position", read_only=True)
    verified_by = serializers.PrimaryKeyRelatedField(read_only=True, allow_null=True)
    verified_by_name = serializers.SerializerMethodField()
    uil_endorsed_by = serializers.PrimaryKeyRelatedField(read_only=True, allow_null=True)
    uil_endorsed_by_name = serializers.SerializerMethodField()
    advisor = serializers.SerializerMethodField()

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
            "advisor",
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

    @extend_schema_field(AdvisorAssignmentSerializer)
    def get_advisor(self, obj):
        assignments = getattr(obj, "active_advisor_assignments", None)
        if assignments is None:
            assignment = (
                obj.advisor_assignments.filter(is_active=True)
                .select_related("advisor__user", "advisor__department", "assigned_by")
                .order_by("assigned_at", "id")
                .first()
            )
        else:
            assignment = assignments[0] if assignments else None
        if assignment is None:
            return None
        return AdvisorAssignmentSerializer(assignment).data


class PlacementCancelSerializer(serializers.Serializer):
    reason = serializers.CharField(required=True, allow_blank=False, max_length=2000)


class AdvisorAssignSerializer(serializers.Serializer):
    advisor = serializers.IntegerField(min_value=1)
    reason = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=2000,
        default="",
    )
