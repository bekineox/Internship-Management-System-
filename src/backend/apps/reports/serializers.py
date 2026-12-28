from django.utils import timezone
from rest_framework import serializers

from apps.documents.serializers import DocumentSerializer

from .models import FinalReport


class FinalReportSerializer(serializers.ModelSerializer):
    document = DocumentSerializer(read_only=True)
    student_number = serializers.CharField(
        source="placement.application.student.student_number",
        read_only=True,
    )
    student_name = serializers.CharField(
        source="placement.application.student.user.full_name",
        read_only=True,
    )
    company_name = serializers.CharField(
        source="placement.application.position.company.name",
        read_only=True,
    )
    late_acknowledged_by_name = serializers.SerializerMethodField()
    submitted_local_date = serializers.SerializerMethodField()

    class Meta:
        model = FinalReport
        fields = [
            "id",
            "placement",
            "student_number",
            "student_name",
            "company_name",
            "document",
            "submitted_at",
            "submitted_local_date",
            "is_late",
            "late_acknowledged_by",
            "late_acknowledged_by_name",
            "late_acknowledged_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_late_acknowledged_by_name(self, obj) -> str | None:
        return obj.late_acknowledged_by.full_name if obj.late_acknowledged_by_id else None

    def get_submitted_local_date(self, obj) -> str:
        return timezone.localtime(obj.submitted_at).date().isoformat()


class FinalReportUploadSerializer(serializers.Serializer):
    file = serializers.FileField()


class ReportDeadlineSerializer(serializers.Serializer):
    report_deadline = serializers.DateField()


class LateReportAcknowledgeSerializer(serializers.Serializer):
    note = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=2000,
        default="",
    )
