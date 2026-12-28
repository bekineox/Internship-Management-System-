"""Placement endpoints: role-scoped reads, UIL endorsement, coordinator cancellation (FR-10)."""

from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.pagination import StandardPagination
from apps.common.permissions import IsCoordinator, IsStudent, IsUILAdmin
from apps.common.query import parse_int_param

from .models import AdvisorAssignment, Placement, PlacementChangeRequest
from .selectors import (
    change_request_queryset,
    change_requests_visible_to,
    filter_change_requests,
    filter_placements,
    get_visible_change_request,
    get_visible_placement,
    placement_queryset,
    placements_visible_to,
)
from .serializers import (
    AdvisorAssignmentSerializer,
    AdvisorAssignSerializer,
    ChangeRequestCreateSerializer,
    ChangeRequestDecisionSerializer,
    PlacementCancelSerializer,
    PlacementChangeRequestSerializer,
    PlacementSerializer,
)
from .services import (
    assign_advisor,
    cancel_placement,
    decide_change_request_coordinator,
    decide_change_request_uil,
    endorse_placement,
    submit_change_request,
    withdraw_change_request,
)


def _parse_status(request):
    raw = (request.query_params.get("status") or "").strip()
    if not raw:
        return None
    if raw not in Placement.Status.values:
        raise ValidationError(
            {"status": [f"Select a valid status ({', '.join(Placement.Status.values)})."]}
        )
    return raw


def _serialized_placement(pk):
    return PlacementSerializer(placement_queryset().get(pk=pk)).data


class PlacementListView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Placements"],
        summary="List/filter placements in the caller's scope",
        description=(
            "Students see their own placements, Coordinators see placements of students in "
            "their department, UIL Admin sees all, Supervisors see placements at their own "
            "company, and Advisors see placements with an advisor assignment row for them "
            "(active or historical)."
        ),
        parameters=[
            OpenApiParameter(
                name="status",
                type=str,
                location=OpenApiParameter.QUERY,
                description=(
                    "Filter by status (PENDING_ENDORSEMENT, OFFICIAL, COMPLETED, CANCELLED)."
                ),
            ),
            OpenApiParameter(
                name="company",
                type=int,
                location=OpenApiParameter.QUERY,
                description="Filter by company id.",
            ),
            OpenApiParameter(
                name="search",
                type=str,
                location=OpenApiParameter.QUERY,
                description="Search student number/name, position title, company name.",
            ),
        ],
        responses=PlacementSerializer(many=True),
    )
    def get(self, request):
        queryset = placements_visible_to(request.user)
        queryset = filter_placements(
            queryset,
            status=_parse_status(request),
            company=parse_int_param(request.query_params, "company"),
            search=(request.query_params.get("search") or "").strip(),
        )
        paginator = StandardPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        return paginator.get_paginated_response(PlacementSerializer(page, many=True).data)


class PlacementDetailView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Placements"],
        summary="Retrieve a placement in the caller's scope",
        responses=PlacementSerializer,
    )
    def get(self, request, pk):
        placement = get_visible_placement(request.user, pk)
        return Response(PlacementSerializer(placement).data)


class PlacementEndorseView(APIView):
    permission_classes = [IsUILAdmin]

    @extend_schema(
        tags=["Placements"],
        summary="Endorse a placement (UIL Admin)",
        description=(
            "With mandatory endorsement, moves a PENDING_ENDORSEMENT placement to OFFICIAL and "
            "the application to PLACED. With optional endorsement, records endorsement on an "
            "OFFICIAL placement without changing status."
        ),
        request=None,
        responses={200: PlacementSerializer},
    )
    def post(self, request, pk):
        placement = endorse_placement(request.user, pk, request=request)
        return Response(_serialized_placement(placement.pk))


class PlacementCancelView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Placements"],
        summary="Cancel a placement and release its slot (Coordinator)",
        request=PlacementCancelSerializer,
        responses={200: PlacementSerializer},
    )
    def post(self, request, pk):
        serializer = PlacementCancelSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        placement = cancel_placement(
            request.user,
            pk,
            reason=serializer.validated_data["reason"],
            request=request,
        )
        return Response(_serialized_placement(placement.pk))


class PlacementAdvisorAssignView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Placements"],
        summary="Assign or reassign the academic advisor for an official placement",
        description=(
            "Department Coordinator only. Reassigning requires a non-empty reason and closes "
            "the active assignment row before creating a new one; history rows are preserved."
        ),
        request=AdvisorAssignSerializer,
        responses={200: PlacementSerializer},
    )
    def post(self, request, pk):
        serializer = AdvisorAssignSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        placement = assign_advisor(
            request.user,
            pk,
            advisor_id=serializer.validated_data["advisor"],
            reason=serializer.validated_data.get("reason", ""),
            request=request,
        )
        return Response(_serialized_placement(placement.pk))


class PlacementAdvisorAssignmentListView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Placements"],
        summary="List advisor assignment history for a placement in the caller's scope",
        responses=AdvisorAssignmentSerializer(many=True),
    )
    def get(self, request, pk):
        placement = get_visible_placement(request.user, pk)
        queryset = (
            AdvisorAssignment.objects.filter(placement=placement)
            .select_related(
                "advisor__user",
                "advisor__department",
                "assigned_by",
            )
            .order_by("assigned_at", "id")
        )
        paginator = StandardPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        return paginator.get_paginated_response(
            AdvisorAssignmentSerializer(page, many=True).data
        )


# ---------------------------------------------------------------------------
# Company change requests (A-13, A-45)
# ---------------------------------------------------------------------------


def _serialized_change_request(pk):
    return PlacementChangeRequestSerializer(change_request_queryset().get(pk=pk)).data


def _parse_change_request_status(request):
    raw = (request.query_params.get("status") or "").strip()
    if not raw:
        return None
    if raw not in PlacementChangeRequest.Status.values:
        raise ValidationError(
            {
                "status": [
                    "Select a valid status "
                    f"({', '.join(PlacementChangeRequest.Status.values)})."
                ]
            }
        )
    return raw


class PlacementChangeRequestCreateView(APIView):
    permission_classes = [IsStudent]
    parser_classes = [MultiPartParser, FormParser]

    @extend_schema(
        tags=["Placements"],
        summary="Submit a company change request with appeal document (owning Student)",
        description=(
            "Owning Student only; placement must be OFFICIAL and have no open change "
            "request. The target position must exist, be ACTIVE with an active company "
            "different from the current company, and have a free slot. The appeal "
            "document (PDF/JPG/PNG) is validated by the shared upload validator and "
            "stored privately."
        ),
        request=ChangeRequestCreateSerializer,
        responses={status.HTTP_201_CREATED: PlacementChangeRequestSerializer},
    )
    def post(self, request, pk):
        serializer = ChangeRequestCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        change_request = submit_change_request(
            request.user,
            pk,
            requested_position=serializer.validated_data["requested_position"],
            reason=serializer.validated_data["reason"],
            uploaded_file=serializer.validated_data["file"],
            request=request,
        )
        return Response(
            _serialized_change_request(change_request.pk),
            status=status.HTTP_201_CREATED,
        )


class ChangeRequestListView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Placements"],
        summary="List/filter placement change requests in the caller's scope",
        description=(
            "Students see their own requests, Advisors see placements with any "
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
                name="status",
                type=str,
                location=OpenApiParameter.QUERY,
                description=(
                    "Filter by status (PENDING, AWAITING_UIL, APPROVED, REJECTED, "
                    "WITHDRAWN)."
                ),
            ),
        ],
        responses=PlacementChangeRequestSerializer(many=True),
    )
    def get(self, request):
        queryset = filter_change_requests(
            change_requests_visible_to(request.user),
            placement=parse_int_param(request.query_params, "placement"),
            status=_parse_change_request_status(request),
        )
        paginator = StandardPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        return paginator.get_paginated_response(
            PlacementChangeRequestSerializer(page, many=True).data
        )


class ChangeRequestDetailView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Placements"],
        summary="Retrieve a placement change request in the caller's scope",
        responses=PlacementChangeRequestSerializer,
    )
    def get(self, request, pk):
        change_request = get_visible_change_request(request.user, pk)
        return Response(PlacementChangeRequestSerializer(change_request).data)


class ChangeRequestCoordinatorDecisionView(APIView):
    permission_classes = [IsCoordinator]

    @extend_schema(
        tags=["Placements"],
        summary="Approve or reject a pending company change request (Coordinator)",
        description=(
            "Department Coordinator only. Approval moves the request to AWAITING_UIL; "
            "rejection closes it and requires a note. The original placement remains in "
            "force until UIL approval."
        ),
        request=ChangeRequestDecisionSerializer,
        responses={200: PlacementChangeRequestSerializer},
    )
    def post(self, request, pk):
        serializer = ChangeRequestDecisionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        change_request = decide_change_request_coordinator(
            request.user,
            pk,
            decision=serializer.validated_data["decision"],
            note=serializer.validated_data.get("note", ""),
            request=request,
        )
        return Response(_serialized_change_request(change_request.pk))


class ChangeRequestUILDecisionView(APIView):
    permission_classes = [IsUILAdmin]

    @extend_schema(
        tags=["Placements"],
        summary="Reject or approve/execute a company change request (UIL Admin)",
        description=(
            "Active UIL Admin only. Rejection requires a note and keeps the original "
            "placement in force. Approval revalidates the old placement/application and "
            "target position, then cancels the old placement/application, creates a new "
            "PLACED application and OFFICIAL placement, and carries over the same "
            "advisor only when still eligible."
        ),
        request=ChangeRequestDecisionSerializer,
        responses={200: PlacementChangeRequestSerializer},
    )
    def post(self, request, pk):
        serializer = ChangeRequestDecisionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        change_request = decide_change_request_uil(
            request.user,
            pk,
            decision=serializer.validated_data["decision"],
            note=serializer.validated_data.get("note", ""),
            request=request,
        )
        return Response(_serialized_change_request(change_request.pk))


class ChangeRequestWithdrawView(APIView):
    permission_classes = [IsStudent]

    @extend_schema(
        tags=["Placements"],
        summary="Withdraw an open company change request (owning Student)",
        description=(
            "Owning Student only. A PENDING or AWAITING_UIL request becomes WITHDRAWN; "
            "the original placement stays in force."
        ),
        request=None,
        responses={200: PlacementChangeRequestSerializer},
    )
    def post(self, request, pk):
        change_request = withdraw_change_request(request.user, pk, request=request)
        return Response(_serialized_change_request(change_request.pk))
