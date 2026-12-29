from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.applications.serializers import (
    PositionSummarySerializer,
    StudentSummarySerializer,
)
from apps.documents.models import CompletionCertificate
from apps.documents.serializers import CompletionCertificateSerializer

from .models import FinalGrade


class FinalGradeSerializer(serializers.ModelSerializer):
    """Read representation of a placement's final grade and certificate."""

    placement_status = serializers.CharField(source="placement.status", read_only=True)
    student = StudentSummarySerializer(source="placement.application.student", read_only=True)
    position = PositionSummarySerializer(source="placement.application.position", read_only=True)
    entered_by_name = serializers.SerializerMethodField()
    finalized_by_name = serializers.SerializerMethodField()
    completion_certificate = serializers.SerializerMethodField()

    class Meta:
        model = FinalGrade
        fields = [
            "placement",
            "placement_status",
            "student",
            "position",
            "status",
            "letter_grade",
            "numeric_score",
            "provisional_reason",
            "remarks",
            "entered_by",
            "entered_by_name",
            "entered_at",
            "finalized_by",
            "finalized_by_name",
            "finalized_at",
            "updated_at",
            "completion_certificate",
        ]
        read_only_fields = fields

    def get_entered_by_name(self, obj) -> str | None:
        return obj.entered_by.full_name if obj.entered_by_id else None

    def get_finalized_by_name(self, obj) -> str | None:
        return obj.finalized_by.full_name if obj.finalized_by_id else None

    @extend_schema_field(CompletionCertificateSerializer)
    def get_completion_certificate(self, obj) -> dict | None:
        try:
            certificate = obj.placement.completion_certificate
        except CompletionCertificate.DoesNotExist:
            return None
        return CompletionCertificateSerializer(certificate).data


class FinalGradeProvisionalSerializer(serializers.Serializer):
    letter_grade = serializers.CharField(max_length=5)
    numeric_score = serializers.DecimalField(
        max_digits=5,
        decimal_places=2,
        min_value=0,
        max_value=100,
        required=False,
        allow_null=True,
    )
    remarks = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=2000,
        default="",
    )
    provisional_reason = serializers.CharField(
        required=True,
        allow_blank=False,
        max_length=2000,
    )


class FinalGradeProposeSerializer(serializers.Serializer):
    letter_grade = serializers.CharField(max_length=5)
    numeric_score = serializers.DecimalField(
        max_digits=5,
        decimal_places=2,
        min_value=0,
        max_value=100,
        required=False,
        allow_null=True,
    )
    remarks = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=2000,
        default="",
    )
