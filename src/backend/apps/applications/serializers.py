from rest_framework import serializers

from apps.accounts.models import Student
from apps.opportunities.models import Position
from apps.opportunities.serializers import CompanySummarySerializer

from .models import Application


class DepartmentSummarySerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    name = serializers.CharField(read_only=True)
    code = serializers.CharField(read_only=True)


class ProgramSummarySerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    name = serializers.CharField(read_only=True)
    code = serializers.CharField(read_only=True)
    department = DepartmentSummarySerializer(read_only=True)


class StudentSummarySerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(source="user.full_name", read_only=True)
    username = serializers.CharField(source="user.username", read_only=True)
    email = serializers.EmailField(source="user.email", read_only=True)
    is_active = serializers.BooleanField(source="user.is_active", read_only=True)
    program = ProgramSummarySerializer(read_only=True)
    department = DepartmentSummarySerializer(read_only=True)

    class Meta:
        model = Student
        fields = [
            "id",
            "student_number",
            "full_name",
            "username",
            "email",
            "is_active",
            "program",
            "department",
            "eligibility_status",
        ]
        read_only_fields = fields


class PositionSummarySerializer(serializers.ModelSerializer):
    company = CompanySummarySerializer(read_only=True)

    class Meta:
        model = Position
        fields = [
            "id",
            "title",
            "company",
            "duration_weeks",
            "year",
            "semester",
            "slots",
            "status",
            "application_deadline",
        ]
        read_only_fields = fields


class ApplicationSerializer(serializers.ModelSerializer):
    """Read representation of an application, including current letter ids."""

    student = StudentSummarySerializer(read_only=True)
    position = PositionSummarySerializer(read_only=True)
    reviewed_by = serializers.PrimaryKeyRelatedField(read_only=True, allow_null=True)
    reviewed_by_name = serializers.SerializerMethodField()
    request_letter_document_id = serializers.IntegerField(read_only=True, allow_null=True)
    acceptance_letter_document_id = serializers.IntegerField(read_only=True, allow_null=True)
    placement = serializers.SerializerMethodField()

    class Meta:
        model = Application
        fields = [
            "id",
            "student",
            "position",
            "status",
            "applied_at",
            "reviewed_by",
            "reviewed_by_name",
            "reviewed_at",
            "decision_note",
            "request_letter_document_id",
            "acceptance_letter_document_id",
            "placement",
            "updated_at",
        ]
        read_only_fields = fields

    def get_reviewed_by_name(self, obj) -> str | None:
        return obj.reviewed_by.full_name if obj.reviewed_by_id else None

    def get_placement(self, obj) -> dict | None:
        placement = getattr(obj, "placement", None)
        if placement is None:
            return None
        return {
            "id": placement.pk,
            "status": placement.status,
            "start_date": placement.start_date,
            "end_date": placement.end_date,
        }


class ApplicationCreateSerializer(serializers.Serializer):
    # The position id is resolved in the service so out-of-scope/non-visible positions
    # consistently return 404 instead of leaking existence through a 400 validation error.
    position = serializers.IntegerField(min_value=1)


class ApproveApplicationSerializer(serializers.Serializer):
    note = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=2000,
        default="",
    )


class RejectApplicationSerializer(serializers.Serializer):
    note = serializers.CharField(required=True, allow_blank=False, max_length=2000)


class CancelApplicationSerializer(serializers.Serializer):
    note = serializers.CharField(required=True, allow_blank=False, max_length=2000)


class AcceptanceLetterUploadSerializer(serializers.Serializer):
    file = serializers.FileField()


class VerifyAcceptanceSerializer(serializers.Serializer):
    start_date = serializers.DateField()
    end_date = serializers.DateField()
