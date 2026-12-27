from django.contrib.auth.validators import UnicodeUsernameValidator
from django.core.exceptions import ObjectDoesNotExist
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.companies.models import Company
from apps.departments.models import AcademicProgram, Department

from .models import User


class ProfileSummarySerializer(serializers.Serializer):
    """Read-only role profile embedded in user responses. Only relevant keys are present."""

    kind = serializers.CharField()
    id = serializers.IntegerField()
    # Student profile
    student_number = serializers.CharField(required=False)
    academic_year = serializers.CharField(required=False)
    eligibility_status = serializers.CharField(required=False)
    program_id = serializers.IntegerField(required=False)
    program_name = serializers.CharField(required=False)
    # Student, coordinator and advisor profiles
    department_id = serializers.IntegerField(required=False)
    department_name = serializers.CharField(required=False)
    department_code = serializers.CharField(required=False)
    # Supervisor profile
    company_id = serializers.IntegerField(required=False)
    company_name = serializers.CharField(required=False)
    job_title = serializers.CharField(required=False)


def _profile_summary(user):
    """Compact role profile embedded in user responses (avoids extra client calls)."""
    if user.role == User.Role.STUDENT:
        try:
            profile = user.student_profile
        except ObjectDoesNotExist:
            return None
        return {
            "kind": "student",
            "id": profile.pk,
            "student_number": profile.student_number,
            "academic_year": profile.academic_year,
            "eligibility_status": profile.eligibility_status,
            "program_id": profile.program_id,
            "program_name": profile.program.name,
            "department_id": profile.program.department_id,
            "department_name": profile.program.department.name,
            "department_code": profile.program.department.code,
        }

    if user.role in (User.Role.COORDINATOR, User.Role.ADVISOR):
        attribute = (
            "coordinator_profile"
            if user.role == User.Role.COORDINATOR
            else "advisor_profile"
        )
        try:
            profile = getattr(user, attribute)
        except ObjectDoesNotExist:
            return None
        return {
            "kind": "coordinator" if user.role == User.Role.COORDINATOR else "advisor",
            "id": profile.pk,
            "department_id": profile.department_id,
            "department_name": profile.department.name,
            "department_code": profile.department.code,
        }

    if user.role == User.Role.SUPERVISOR:
        try:
            profile = user.supervisor_profile
        except ObjectDoesNotExist:
            return None
        return {
            "kind": "supervisor",
            "id": profile.pk,
            "company_id": profile.company_id,
            "company_name": profile.company.name,
            "job_title": profile.job_title,
        }

    return None


class UserSerializer(serializers.ModelSerializer):
    profile = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "email",
            "full_name",
            "role",
            "is_active",
            "must_change_password",
            "date_joined",
            "last_login",
            "profile",
        ]
        read_only_fields = fields

    @extend_schema_field(ProfileSummarySerializer(allow_null=True))
    def get_profile(self, obj):
        return _profile_summary(obj)


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150, trim_whitespace=True)
    password = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
        style={"input_type": "password"},
    )


class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True, trim_whitespace=False)
    new_password = serializers.CharField(write_only=True, trim_whitespace=False)


class UserCreateSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150, validators=[UnicodeUsernameValidator()])
    email = serializers.EmailField(max_length=254)
    full_name = serializers.CharField(max_length=150)
    role = serializers.ChoiceField(choices=User.Role.choices)
    # Role-specific profile fields (ignored when not applicable to the chosen role)
    student_number = serializers.CharField(
        max_length=50, required=False, allow_blank=True, allow_null=True
    )
    program = serializers.PrimaryKeyRelatedField(
        queryset=AcademicProgram.objects.all(), required=False, allow_null=True
    )
    academic_year = serializers.CharField(
        max_length=20, required=False, allow_blank=True, allow_null=True
    )
    department = serializers.PrimaryKeyRelatedField(
        queryset=Department.objects.all(), required=False, allow_null=True
    )
    company = serializers.PrimaryKeyRelatedField(
        queryset=Company.objects.all(), required=False, allow_null=True
    )
    job_title = serializers.CharField(
        max_length=100, required=False, allow_blank=True, allow_null=True
    )

    def validate_username(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("This field may not be blank.")
        return value

    def validate_email(self, value):
        return value.strip()

    def validate_full_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("This field may not be blank.")
        return value

    def validate(self, attrs):
        role = attrs["role"]
        errors = {}

        if role == User.Role.STUDENT:
            if not (attrs.get("student_number") or "").strip():
                errors["student_number"] = "This field is required for students."
            if attrs.get("program") is None:
                errors["program"] = "This field is required for students."
            if not (attrs.get("academic_year") or "").strip():
                errors["academic_year"] = "This field is required for students."
        elif role in (User.Role.COORDINATOR, User.Role.ADVISOR):
            if attrs.get("department") is None:
                errors["department"] = "This field is required for this role."
        elif role == User.Role.SUPERVISOR:
            if attrs.get("company") is None:
                errors["company"] = "This field is required for supervisors."

        if errors:
            raise serializers.ValidationError(errors)
        return attrs


class UserUpdateSerializer(serializers.Serializer):
    full_name = serializers.CharField(max_length=150, required=False)
    email = serializers.EmailField(max_length=254, required=False)
    is_active = serializers.BooleanField(required=False)
    # Supervisor binding fields (UIL Admin only; rejected for other roles).
    company = serializers.PrimaryKeyRelatedField(
        queryset=Company.objects.all(), required=False
    )
    job_title = serializers.CharField(max_length=100, required=False, allow_blank=True)


class UserCreateResponseSerializer(serializers.Serializer):
    user = UserSerializer()
    temporary_password = serializers.CharField()


class TemporaryPasswordResponseSerializer(serializers.Serializer):
    detail = serializers.CharField()
    temporary_password = serializers.CharField()


class DetailSerializer(serializers.Serializer):
    detail = serializers.CharField()
