"""Logbook, attendance and supervisor-summary endpoints (FR-11..FR-13, FR-15, C-03)."""

from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.pagination import StandardPagination
from apps.common.permissions import IsSupervisor
from apps.common.query import parse_date_param, parse_int_param

from .models import Attendance, LogEntry
from .selectors import (
    attendance_records_visible_to,
    filter_attendance,
    filter_log_entries,
    filter_supervisor_summary,
    get_visible_attendance,
    get_visible_log_entry,
    log_entries_visible_to,
    log_entry_queryset,
    supervisor_log_summary_queryset,
)
from .serializers import (
    AttendanceClassifySerializer,
    AttendanceCreateSerializer,
    AttendanceSerializer,
    AttendanceUpdateSerializer,
    LogEntryCreateSerializer,
    LogEntryFeedbackCreateSerializer,
    LogEntryFeedbackSerializer,
    LogEntrySerializer,
    LogEntryUpdateSerializer,
    SupervisorLogSummarySerializer,
)
from .services import (
    add_logbook_feedback,
    classify_attendance,
    create_log_entry,
    record_attendance,
    update_attendance,
    update_log_entry,
)


def _parse_choice(request, name, choices):
    raw = (request.query_params.get(name) or "").strip()
    if not raw:
        return None
    if raw not in choices:
        raise ValidationError(
            {name: [f"Select a valid value ({', '.join(choices)})."]}
        )
    return raw


def _serialized_log_entry(pk):
    return LogEntrySerializer(log_entry_queryset().get(pk=pk)).data


def _serialized_attendance(pk):
    return AttendanceSerializer(
        Attendance.objects.select_related("recorded_by", "classified_by").get(pk=pk)
    ).data


class LogEntryListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Logbooks"],
        summary="List/filter logbook entries in the caller's scope",
        description=(
            "Students see entries for their own placements, Advisors see entries for "
            "placements with an assignment row (active or historical), Coordinators see "
            "own-department entries and UIL Admin sees all. Supervisors receive 403 and "
            "use /api/supervisor/log-summary/ instead."
        ),
        parameters=[
            OpenApiParameter(
                name="placement",
                type=int,
                location=OpenApiParameter.QUERY,
                description="Filter by placement id.",
            ),
            OpenApiParameter(
                name="entry_type",
                type=str,
                location=OpenApiParameter.QUERY,
                description="Filter by entry type (DAILY, WEEKLY).",
            ),
            OpenApiParameter(
                name="date_from",
                type=str,
                location=OpenApiParameter.QUERY,
                description="Filter entry_date >= date (YYYY-MM-DD).",
            ),
            OpenApiParameter(
                name="date_to",
                type=str,
                location=OpenApiParameter.QUERY,
                description="Filter entry_date <= date (YYYY-MM-DD).",
            ),
        ],
        responses=LogEntrySerializer(many=True),
    )
    def get(self, request):
        queryset = filter_log_entries(
            log_entries_visible_to(request.user),
            placement=parse_int_param(request.query_params, "placement"),
            entry_type=_parse_choice(
                request, "entry_type", LogEntry.EntryType.values
            ),
            date_from=parse_date_param(request.query_params, "date_from"),
            date_to=parse_date_param(request.query_params, "date_to"),
        )
        paginator = StandardPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        return paginator.get_paginated_response(LogEntrySerializer(page, many=True).data)

    @extend_schema(
        tags=["Logbooks"],
        summary="Create a logbook entry (Student, own official placement)",
        request=LogEntryCreateSerializer,
        responses={201: LogEntrySerializer},
    )
    def post(self, request):
        serializer = LogEntryCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        entry = create_log_entry(
            request.user,
            placement_id=data["placement"],
            entry_type=data.get("entry_type", LogEntry.EntryType.DAILY),
            entry_date=data["entry_date"],
            hours_worked=data["hours_worked"],
            activities=data["activities"],
            issues=data.get("issues", ""),
            request=request,
        )
        return Response(_serialized_log_entry(entry.pk), status=201)


class LogEntryDetailView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Logbooks"],
        summary="Retrieve a logbook entry in the caller's scope",
        responses=LogEntrySerializer,
    )
    def get(self, request, pk):
        entry = get_visible_log_entry(request.user, pk)
        return Response(LogEntrySerializer(entry).data)

    @extend_schema(
        tags=["Logbooks"],
        summary="Edit a logbook entry (owning Student while placement is active)",
        request=LogEntryUpdateSerializer,
        responses={200: LogEntrySerializer},
    )
    def patch(self, request, pk):
        serializer = LogEntryUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        entry = update_log_entry(
            request.user,
            pk,
            changes=dict(serializer.validated_data),
            request=request,
        )
        return Response(_serialized_log_entry(entry.pk))


class LogEntryFeedbackCreateView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Logbooks"],
        summary="Add feedback to a logbook entry (currently assigned Advisor)",
        request=LogEntryFeedbackCreateSerializer,
        responses={201: LogEntryFeedbackSerializer},
    )
    def post(self, request, pk):
        serializer = LogEntryFeedbackCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        feedback = add_logbook_feedback(
            request.user,
            pk,
            comment=serializer.validated_data["comment"],
            request=request,
        )
        return Response(
            LogEntryFeedbackSerializer(feedback).data,
            status=201,
        )


class AttendanceListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Attendance"],
        summary="List/filter attendance records in the caller's scope",
        parameters=[
            OpenApiParameter(
                name="placement",
                type=int,
                location=OpenApiParameter.QUERY,
                description="Filter by placement id.",
            ),
            OpenApiParameter(
                name="status",
                type=str,
                location=OpenApiParameter.QUERY,
                description="Filter by status (PRESENT, ABSENT_EXCUSED, ABSENT_UNEXCUSED).",
            ),
            OpenApiParameter(
                name="date_from",
                type=str,
                location=OpenApiParameter.QUERY,
                description="Filter attendance_date >= date (YYYY-MM-DD).",
            ),
            OpenApiParameter(
                name="date_to",
                type=str,
                location=OpenApiParameter.QUERY,
                description="Filter attendance_date <= date (YYYY-MM-DD).",
            ),
        ],
        responses=AttendanceSerializer(many=True),
    )
    def get(self, request):
        queryset = filter_attendance(
            attendance_records_visible_to(request.user),
            placement=parse_int_param(request.query_params, "placement"),
            status=_parse_choice(request, "status", Attendance.Status.values),
            date_from=parse_date_param(request.query_params, "date_from"),
            date_to=parse_date_param(request.query_params, "date_to"),
        )
        paginator = StandardPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        return paginator.get_paginated_response(AttendanceSerializer(page, many=True).data)

    @extend_schema(
        tags=["Attendance"],
        summary="Record daily attendance (Student, own official placement)",
        request=AttendanceCreateSerializer,
        responses={201: AttendanceSerializer},
    )
    def post(self, request):
        serializer = AttendanceCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        attendance = record_attendance(
            request.user,
            placement_id=data["placement"],
            attendance_date=data["attendance_date"],
            status=data["status"],
            hours_worked=data.get("hours_worked"),
            remarks=data.get("remarks", ""),
            request=request,
        )
        return Response(_serialized_attendance(attendance.pk), status=201)


class AttendanceDetailView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Attendance"],
        summary="Retrieve an attendance record in the caller's scope",
        responses=AttendanceSerializer,
    )
    def get(self, request, pk):
        attendance = get_visible_attendance(request.user, pk)
        return Response(AttendanceSerializer(attendance).data)

    @extend_schema(
        tags=["Attendance"],
        summary="Edit a student-recorded attendance row",
        request=AttendanceUpdateSerializer,
        responses={200: AttendanceSerializer},
    )
    def patch(self, request, pk):
        serializer = AttendanceUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        attendance = update_attendance(
            request.user,
            pk,
            changes=dict(serializer.validated_data),
            request=request,
        )
        return Response(_serialized_attendance(attendance.pk))


class AttendanceClassifyView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Attendance"],
        summary="Classify an absence as excused or unexcused (Advisor/Coordinator)",
        request=AttendanceClassifySerializer,
        responses={200: AttendanceSerializer},
    )
    def post(self, request, pk):
        serializer = AttendanceClassifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        attendance = classify_attendance(
            request.user,
            pk,
            status=data["status"],
            remarks=data.get("remarks"),
            request=request,
        )
        return Response(_serialized_attendance(attendance.pk))


class SupervisorLogSummaryView(APIView):
    permission_classes = [IsSupervisor]

    @extend_schema(
        tags=["Logbooks"],
        summary="Read-only log summary for interns at the supervisor's company (C-03)",
        description=(
            "Supervisor only. Returns placement/student/position basics plus log entry "
            "counts, total hours and log entries for OFFICIAL/COMPLETED placements at the "
            "supervisor's own company. Never includes attendance, feedback, documents, "
            "grades or applications."
        ),
        parameters=[
            OpenApiParameter(
                name="placement",
                type=int,
                location=OpenApiParameter.QUERY,
                description="Filter by placement id.",
            ),
        ],
        responses=SupervisorLogSummarySerializer(many=True),
    )
    def get(self, request):
        queryset = filter_supervisor_summary(
            supervisor_log_summary_queryset(request.user),
            placement=parse_int_param(request.query_params, "placement"),
        )
        paginator = StandardPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        return paginator.get_paginated_response(
            SupervisorLogSummarySerializer(page, many=True).data
        )
