from decimal import Decimal

from rest_framework import serializers

from apps.placements.models import Placement

from .models import Attendance, LogEntry, LogEntryFeedback


class LogEntryFeedbackSerializer(serializers.ModelSerializer):
    author = serializers.PrimaryKeyRelatedField(read_only=True)
    author_user_id = serializers.IntegerField(source="author.user_id", read_only=True)
    author_name = serializers.CharField(source="author.user.full_name", read_only=True)

    class Meta:
        model = LogEntryFeedback
        fields = [
            "id",
            "log_entry",
            "author",
            "author_user_id",
            "author_name",
            "comment",
            "created_at",
        ]
        read_only_fields = fields


class LogEntrySerializer(serializers.ModelSerializer):
    feedback = LogEntryFeedbackSerializer(many=True, read_only=True)

    class Meta:
        model = LogEntry
        fields = [
            "id",
            "placement",
            "entry_type",
            "entry_date",
            "hours_worked",
            "activities",
            "issues",
            "feedback",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class LogEntryCreateSerializer(serializers.Serializer):
    placement = serializers.IntegerField(min_value=1)
    entry_type = serializers.ChoiceField(
        choices=LogEntry.EntryType.choices,
        required=False,
        default=LogEntry.EntryType.DAILY,
    )
    entry_date = serializers.DateField()
    hours_worked = serializers.DecimalField(
        max_digits=5,
        decimal_places=1,
        min_value=Decimal("0.1"),
    )
    activities = serializers.CharField(max_length=5000)
    issues = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=5000,
        default="",
    )


class LogEntryUpdateSerializer(serializers.Serializer):
    entry_type = serializers.ChoiceField(
        choices=LogEntry.EntryType.choices,
        required=False,
    )
    entry_date = serializers.DateField(required=False)
    hours_worked = serializers.DecimalField(
        max_digits=5,
        decimal_places=1,
        min_value=Decimal("0.1"),
        required=False,
    )
    activities = serializers.CharField(max_length=5000, required=False)
    issues = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=5000,
    )


class LogEntryFeedbackCreateSerializer(serializers.Serializer):
    comment = serializers.CharField(max_length=5000)


class AttendanceSerializer(serializers.ModelSerializer):
    recorded_by_name = serializers.SerializerMethodField()
    classified_by_name = serializers.SerializerMethodField()

    class Meta:
        model = Attendance
        fields = [
            "id",
            "placement",
            "attendance_date",
            "status",
            "hours_worked",
            "remarks",
            "recorded_by",
            "recorded_by_name",
            "classified_by",
            "classified_by_name",
            "classified_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_recorded_by_name(self, obj) -> str | None:
        return obj.recorded_by.full_name if obj.recorded_by_id else None

    def get_classified_by_name(self, obj) -> str | None:
        return obj.classified_by.full_name if obj.classified_by_id else None


class AttendanceCreateSerializer(serializers.Serializer):
    placement = serializers.IntegerField(min_value=1)
    attendance_date = serializers.DateField()
    status = serializers.ChoiceField(choices=Attendance.Status.choices)
    hours_worked = serializers.DecimalField(
        max_digits=4,
        decimal_places=1,
        min_value=Decimal("0.1"),
        max_value=Decimal("24.0"),
        required=False,
        allow_null=True,
    )
    remarks = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=2000,
        default="",
    )


class AttendanceUpdateSerializer(serializers.Serializer):
    attendance_date = serializers.DateField(required=False)
    status = serializers.ChoiceField(choices=Attendance.Status.choices, required=False)
    hours_worked = serializers.DecimalField(
        max_digits=4,
        decimal_places=1,
        min_value=Decimal("0.1"),
        max_value=Decimal("24.0"),
        required=False,
        allow_null=True,
    )
    remarks = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=2000,
    )


class AttendanceClassifySerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=Attendance.Status.choices)
    remarks = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=2000,
    )


class SupervisorStudentSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    student_number = serializers.CharField(read_only=True)
    full_name = serializers.CharField(source="user.full_name", read_only=True)


class SupervisorPositionSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    title = serializers.CharField(read_only=True)


class SupervisorLogEntrySerializer(serializers.ModelSerializer):
    class Meta:
        model = LogEntry
        fields = [
            "id",
            "entry_date",
            "entry_type",
            "hours_worked",
            "activities",
            "issues",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class SupervisorLogSummarySerializer(serializers.ModelSerializer):
    student = SupervisorStudentSerializer(source="application.student", read_only=True)
    position = SupervisorPositionSerializer(source="application.position", read_only=True)
    log_entry_count = serializers.IntegerField(read_only=True)
    total_hours = serializers.DecimalField(
        max_digits=10,
        decimal_places=1,
        read_only=True,
    )
    latest_entry_date = serializers.DateField(read_only=True, allow_null=True)
    entries = SupervisorLogEntrySerializer(many=True, read_only=True)

    class Meta:
        model = Placement
        fields = [
            "id",
            "status",
            "start_date",
            "end_date",
            "student",
            "position",
            "log_entry_count",
            "total_hours",
            "latest_entry_date",
            "entries",
        ]
        read_only_fields = fields
