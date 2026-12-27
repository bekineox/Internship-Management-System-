"""Placement endpoints: role-scoped reads, UIL endorsement, coordinator cancellation (FR-10)."""

from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.pagination import StandardPagination
from apps.common.permissions import IsUILAdmin
from apps.common.query import parse_int_param

from .models import AdvisorAssignment, Placement
from .selectors import (
    filter_placements,
    get_visible_placement,
    placement_queryset,
    placements_visible_to,
)
from .serializers import (
    AdvisorAssignmentSerializer,
    AdvisorAssignSerializer,
    PlacementCancelSerializer,
    PlacementSerializer,
)
from .services import assign_advisor, cancel_placement, endorse_placement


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
