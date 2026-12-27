from rest_framework import serializers

from apps.accounts.models import Student


class StudentSerializer(serializers.ModelSerializer):
    user_id = serializers.IntegerField(read_only=True)
    username = serializers.CharField(source="user.username", read_only=True)
    email = serializers.EmailField(source="user.email", read_only=True)
    full_name = serializers.CharField(source="user.full_name", read_only=True)
    account_is_active = serializers.BooleanField(source="user.is_active", read_only=True)
    program_name = serializers.CharField(source="program.name", read_only=True)
    program_code = serializers.CharField(source="program.code", read_only=True)
    department_id = serializers.IntegerField(source="program.department_id", read_only=True)
    department_name = serializers.CharField(source="program.department.name", read_only=True)
    department_code = serializers.CharField(source="program.department.code", read_only=True)
    eligibility_verified_by_id = serializers.IntegerField(read_only=True, allow_null=True)
    eligibility_verified_by_name = serializers.SerializerMethodField()

    class Meta:
        model = Student
        fields = [
            "id",
            "user_id",
            "username",
            "email",
            "full_name",
            "account_is_active",
            "student_number",
            "academic_year",
            "program_id",
            "program_name",
            "program_code",
            "department_id",
            "department_name",
            "department_code",
            "eligibility_status",
            "eligibility_note",
            "eligibility_verified_by_id",
            "eligibility_verified_by_name",
            "eligibility_verified_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_eligibility_verified_by_name(self, obj) -> str | None:
        if not obj.eligibility_verified_by_id:
            return None
        verifier = obj.eligibility_verified_by
        return verifier.full_name if verifier else None


class EligibilityVerifySerializer(serializers.Serializer):
    status = serializers.ChoiceField(
        choices=[
            (Student.EligibilityStatus.ELIGIBLE, "Eligible"),
            (Student.EligibilityStatus.INELIGIBLE, "Ineligible"),
        ]
    )
    note = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=2000,
        default="",
    )

    def validate_note(self, value):
        return (value or "").strip()

    def validate(self, attrs):
        note = (attrs.get("note") or "").strip()
        attrs["note"] = note
        if attrs["status"] == Student.EligibilityStatus.INELIGIBLE and not note:
            raise serializers.ValidationError(
                {"note": ["A reason note is required when marking a student ineligible."]}
            )
        return attrs
