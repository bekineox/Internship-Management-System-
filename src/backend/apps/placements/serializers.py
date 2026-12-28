from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.applications.serializers import (
    PositionSummarySerializer,
    StudentSummarySerializer,
)
from apps.documents.models import Document
from apps.documents.serializers import DocumentSerializer

from .models import AdvisorAssignment, Placement, PlacementChangeRequest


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


class PlacementChangeRequestSerializer(serializers.ModelSerializer):
    """Read representation of a placement company change request (A-45)."""

    placement_status = serializers.CharField(source="placement.status", read_only=True)
    student = StudentSummarySerializer(source="placement.application.student", read_only=True)
    current_position = PositionSummarySerializer(
        source="placement.application.position", read_only=True
    )
    requested_position = PositionSummarySerializer(read_only=True)
    coordinator_decided_by_name = serializers.SerializerMethodField()
    uil_decided_by_name = serializers.SerializerMethodField()
    appeal_document = serializers.SerializerMethodField()

    class Meta:
        model = PlacementChangeRequest
        fields = [
            "id",
            "placement",
            "placement_status",
            "student",
            "current_position",
            "requested_position",
            "reason",
            "status",
            "coordinator_decision",
            "coordinator_decided_by",
            "coordinator_decided_by_name",
            "coordinator_decided_at",
            "coordinator_note",
            "uil_decision",
            "uil_decided_by",
            "uil_decided_by_name",
            "uil_decided_at",
            "uil_note",
            "appeal_document",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_coordinator_decided_by_name(self, obj) -> str | None:
        return (
            obj.coordinator_decided_by.full_name
            if obj.coordinator_decided_by_id
            else None
        )

    def get_uil_decided_by_name(self, obj) -> str | None:
        return obj.uil_decided_by.full_name if obj.uil_decided_by_id else None

    @extend_schema_field(DocumentSerializer)
    def get_appeal_document(self, obj) -> dict | None:
        documents = getattr(obj, "appeal_documents", None)
        if documents is None:
            document = (
                obj.documents.filter(document_type=Document.DocumentType.APPEAL_DOCUMENT)
                .select_related("uploaded_by")
                .order_by("-id")
                .first()
            )
        else:
            document = documents[0] if documents else None
        if document is None:
            return None
        return DocumentSerializer(document).data


class ChangeRequestCreateSerializer(serializers.Serializer):
    requested_position = serializers.IntegerField(min_value=1)
    reason = serializers.CharField(max_length=2000)
    file = serializers.FileField()


class ChangeRequestDecisionSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(
        choices=[
            (
                PlacementChangeRequest.Decision.APPROVED,
                PlacementChangeRequest.Decision.APPROVED.label,
            ),
            (
                PlacementChangeRequest.Decision.REJECTED,
                PlacementChangeRequest.Decision.REJECTED.label,
            ),
        ]
    )
    note = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=2000,
        default="",
    )
