"""Defense endpoints: scheduling, outcome, cancellation and scoped reads (FR-18, A-42)."""

from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.pagination import StandardPagination
from apps.common.permissions import IsCoordinator
from apps.common.query import parse_int_param

from .models import Defense
from .selectors import defense_queryset, defenses_visible_to, filter_defenses, get_visible_defense
from .serializers import (
    DefenseCancelSerializer,
    DefenseCompleteSerializer,
    DefenseScheduleSerializer,
    DefenseSerializer,
)
from .services import cancel_defense, complete_defense, schedule_defense


def _serialized_defense(pk):
    return DefenseSerializer(defense_queryset().get(pk=pk)).data


def _parse_status(request):
    raw = (request.query_params.get("status") or "").strip()
    if not raw:
        return None
    if raw not in Defense.Status.values:
        raise ValidationError(
            {"status": [f"Select a valid status ({', '.join(Defense.Status.values)})."]}
        )
    return raw


class PlacementDefenseScheduleView(APIView):
    permission_classes = [IsCoordinator]

    @extend_schema(
        tags=["Defenses"],
        summary="Schedule a final defense for an official placement (Coordinator)",
        description=(
            "Department Coordinator only. The placement must be OFFICIAL and have no "
            "other SCHEDULED defense. Notifies the owning student and active advisor. "
            "Attempt history is preserved."
        ),
        request=DefenseScheduleSerializer,
        responses={status.HTTP_201_CREATED: DefenseSerializer},
    )
    def post(self, request, pk):
        serializer = DefenseScheduleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        defense = schedule_defense(
            request.user,
            pk,
            scheduled_at=serializer.validated_data["scheduled_at"],
            venue=serializer.validated_data["venue"],
            notes=serializer.validated_data.get("notes", ""),
            request=request,
        )
        return Response(_serialized_defense(defense.pk), status=status.HTTP_201_CREATED)


class DefenseListView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Defenses"],
        summary="List/filter defenses in the caller's scope",
        description=(
            "Students see defenses for their own placements, Advisors see placements "
            "with any assignment row for them, Coordinators see their department, UIL "
            "Admin sees all. Company Supervisors receive 403."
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
                description="Filter by status (SCHEDULED, COMPLETED, CANCELLED).",
            ),
        ],
        responses=DefenseSerializer(many=True),
    )
    def get(self, request):
        queryset = filter_defenses(
            defenses_visible_to(request.user),
            placement=parse_int_param(request.query_params, "placement"),
            status=_parse_status(request),
        )
        paginator = StandardPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        return paginator.get_paginated_response(DefenseSerializer(page, many=True).data)


class DefenseDetailView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Defenses"],
        summary="Retrieve a defense in the caller's scope",
        responses=DefenseSerializer,
    )
    def get(self, request, pk):
        defense = get_visible_defense(request.user, pk)
        return Response(DefenseSerializer(defense).data)


class DefenseCompleteView(APIView):
    permission_classes = [IsCoordinator]

    @extend_schema(
        tags=["Defenses"],
        summary="Record the outcome of a scheduled defense (Coordinator)",
        description=(
            "Department Coordinator only. Requires a SCHEDULED defense and a PASSED or "
            "FAILED outcome. Completed rows are immutable."
        ),
        request=DefenseCompleteSerializer,
        responses={200: DefenseSerializer},
    )
    def post(self, request, pk):
        serializer = DefenseCompleteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        defense = complete_defense(
            request.user,
            pk,
            outcome=serializer.validated_data["outcome"],
            notes=serializer.validated_data.get("notes"),
            request=request,
        )
        return Response(_serialized_defense(defense.pk))


class DefenseCancelView(APIView):
    permission_classes = [IsCoordinator]

    @extend_schema(
        tags=["Defenses"],
        summary="Cancel a scheduled defense so it can be rescheduled (Coordinator)",
        description=(
            "Department Coordinator only. Only a SCHEDULED defense can be cancelled; "
            "the cancelled row remains in history and a new attempt can be scheduled."
        ),
        request=DefenseCancelSerializer,
        responses={200: DefenseSerializer},
    )
    def post(self, request, pk):
        serializer = DefenseCancelSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        defense = cancel_defense(
            request.user,
            pk,
            reason=serializer.validated_data.get("reason", ""),
            request=request,
        )
        return Response(_serialized_defense(defense.pk))
