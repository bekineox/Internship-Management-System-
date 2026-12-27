"""Final report endpoints: deadline, upload, list/detail, late acknowledgement
(FR-17, C-08, A-06, A-39, A-40)."""

from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.pagination import StandardPagination
from apps.common.permissions import IsCoordinator, IsStudent
from apps.common.query import parse_bool_param, parse_int_param
from apps.placements.selectors import placement_queryset
from apps.placements.serializers import PlacementSerializer

from .selectors import (
    filter_final_reports,
    final_report_queryset,
    final_reports_visible_to,
    get_visible_final_report,
)
from .serializers import (
    FinalReportSerializer,
    FinalReportUploadSerializer,
    LateReportAcknowledgeSerializer,
    ReportDeadlineSerializer,
)
from .services import (
    acknowledge_late_report,
    set_report_deadline,
    submit_final_report,
)


def _serialized_report(pk):
    return FinalReportSerializer(final_report_queryset().get(pk=pk)).data


class PlacementReportDeadlineView(APIView):
    permission_classes = [IsCoordinator]

    @extend_schema(
        tags=["Reports"],
        summary="Set/update the final report deadline for an official placement (Coordinator)",
        description=(
            "Department Coordinator only. The placement must be OFFICIAL and have no final "
            "report yet; the deadline must be on or after the placement start date. "
            "Setting the same date is a no-op."
        ),
        request=ReportDeadlineSerializer,
        responses={200: PlacementSerializer},
    )
    def patch(self, request, pk):
        serializer = ReportDeadlineSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        placement = set_report_deadline(
            request.user,
            pk,
            report_deadline=serializer.validated_data["report_deadline"],
            request=request,
        )
        return Response(
            PlacementSerializer(placement_queryset().get(pk=placement.pk)).data
        )


class PlacementFinalReportUploadView(APIView):
    permission_classes = [IsStudent]
    parser_classes = [MultiPartParser, FormParser]

    @extend_schema(
        tags=["Reports"],
        summary="Upload or replace the final report PDF for a placement (owning Student)",
        description=(
            "Owning Student only; placement must be OFFICIAL and have a report deadline. "
            "PDF only, validated through the shared upload validator and stored privately. "
            "Lateness is derived from the Africa/Addis_Ababa local date of submission "
            "against the placement deadline. Earlier report PDFs remain available as "
            "superseded documents. Resubmission resets late acknowledgement."
        ),
        request=FinalReportUploadSerializer,
        responses={status.HTTP_201_CREATED: FinalReportSerializer},
    )
    def post(self, request, pk):
        serializer = FinalReportUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        report = submit_final_report(
            request.user,
            pk,
            serializer.validated_data["file"],
            request=request,
        )
        return Response(
            _serialized_report(report.pk),
            status=status.HTTP_201_CREATED,
        )


class FinalReportListView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Reports"],
        summary="List/filter final reports in the caller's scope",
        description=(
            "Students see their own final report, Advisors see placements with any "
            "assignment row for them, Coordinators see their department, UIL Admin sees "
            "all. Company Supervisors receive 403."
        ),
        parameters=[
            OpenApiParameter(
                name="placement",
                type=int,
                location=OpenApiParameter.QUERY,
                description="Filter by placement id.",
            ),
            OpenApiParameter(
                name="is_late",
                type=bool,
                location=OpenApiParameter.QUERY,
                description="Filter by late flag (true/false).",
            ),
            OpenApiParameter(
                name="acknowledged",
                type=bool,
                location=OpenApiParameter.QUERY,
                description="Filter by late acknowledgement presence (true/false).",
            ),
        ],
        responses=FinalReportSerializer(many=True),
    )
    def get(self, request):
        queryset = filter_final_reports(
            final_reports_visible_to(request.user),
            placement=parse_int_param(request.query_params, "placement"),
            is_late=parse_bool_param(request.query_params, "is_late"),
            acknowledged=parse_bool_param(request.query_params, "acknowledged"),
        )
        paginator = StandardPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        return paginator.get_paginated_response(
            FinalReportSerializer(page, many=True).data
        )


class FinalReportDetailView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Reports"],
        summary="Retrieve a final report in the caller's scope",
        responses=FinalReportSerializer,
    )
    def get(self, request, pk):
        report = get_visible_final_report(request.user, pk)
        return Response(FinalReportSerializer(report).data)


class FinalReportAcknowledgeLateView(APIView):
    permission_classes = [IsCoordinator]

    @extend_schema(
        tags=["Reports"],
        summary="Acknowledge a late final report (department Coordinator)",
        description=(
            "Department Coordinator only. Requires a late report that has not yet been "
            "acknowledged. Acknowledgement is required before grade finalization (M7) and "
            "is reset if the student replaces the report."
        ),
        request=LateReportAcknowledgeSerializer,
        responses={200: FinalReportSerializer},
    )
    def post(self, request, pk):
        serializer = LateReportAcknowledgeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        report = acknowledge_late_report(
            request.user,
            pk,
            note=serializer.validated_data.get("note", ""),
            request=request,
        )
        return Response(_serialized_report(report.pk))
