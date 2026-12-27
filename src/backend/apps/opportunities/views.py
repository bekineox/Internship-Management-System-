"""Internship position endpoints: UIL writes, role-scoped search/filter reads (FR-05/06)."""

from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.pagination import StandardPagination
from apps.common.permissions import IsUILAdmin
from apps.common.query import parse_int_param

from .models import Position
from .selectors import (
    filter_positions,
    get_visible_position,
    positions_visible_to,
)
from .serializers import (
    PositionSerializer,
    PositionUpdateSerializer,
    PositionWriteSerializer,
)
from .services import (
    activate_position,
    create_position,
    retire_position,
    update_position,
)


def _parse_semester(request):
    raw = (request.query_params.get("semester") or "").strip()
    if not raw:
        return None
    try:
        semester = int(raw)
    except ValueError as exc:
        raise ValidationError({"semester": ["Use 1 or 2."]}) from exc
    if semester not in Position.Semester.values:
        raise ValidationError({"semester": ["Use 1 or 2."]})
    return semester


def _parse_status(request):
    raw = (request.query_params.get("status") or "").strip()
    if not raw:
        return None
    if raw not in Position.Status.values:
        raise ValidationError({"status": ["Select a valid status (ACTIVE or RETIRED)."]})
    return raw


class PositionListCreateView(APIView):
    def get_permissions(self):
        if self.request.method == "POST":
            return [IsUILAdmin()]
        return [IsAuthenticated()]

    @extend_schema(
        tags=["Opportunities"],
        summary="List/search internship positions in the caller's scope",
        description=(
            "Students only see ACTIVE positions of ACTIVE companies. Search matches title, "
            "description, requirements, and company name/industry/location (FR-06)."
        ),
        parameters=[
            OpenApiParameter(
                name="search",
                type=str,
                location=OpenApiParameter.QUERY,
                description=(
                    "Search title, description, requirements, and company "
                    "name/industry/location."
                ),
            ),
            OpenApiParameter(
                name="company",
                type=int,
                location=OpenApiParameter.QUERY,
                description="Filter by company id.",
            ),
            OpenApiParameter(
                name="industry",
                type=str,
                location=OpenApiParameter.QUERY,
                description="Case-insensitive company industry filter.",
            ),
            OpenApiParameter(
                name="location",
                type=str,
                location=OpenApiParameter.QUERY,
                description="Case-insensitive company location filter.",
            ),
            OpenApiParameter(
                name="year",
                type=int,
                location=OpenApiParameter.QUERY,
                description="Filter by Ethiopian Calendar academic year (e.g., 2019).",
            ),
            OpenApiParameter(
                name="semester",
                type=int,
                location=OpenApiParameter.QUERY,
                description="Filter by semester (1 or 2).",
            ),
            OpenApiParameter(
                name="status",
                type=str,
                location=OpenApiParameter.QUERY,
                description="Filter by status (ACTIVE/RETIRED); ignored for students.",
            ),
        ],
        responses=PositionSerializer(many=True),
    )
    def get(self, request):
        queryset = positions_visible_to(request.user)
        status_filter = _parse_status(request)
        if request.user.role == "STUDENT":
            # FR-05: students can only ever see active positions regardless of the query.
            status_filter = None

        queryset = filter_positions(
            queryset,
            search=(request.query_params.get("search") or "").strip(),
            company=parse_int_param(request.query_params, "company"),
            industry=(request.query_params.get("industry") or "").strip(),
            location=(request.query_params.get("location") or "").strip(),
            year=parse_int_param(request.query_params, "year"),
            semester=_parse_semester(request),
            status=status_filter,
        )
        paginator = StandardPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        return paginator.get_paginated_response(PositionSerializer(page, many=True).data)

    @extend_schema(
        tags=["Opportunities"],
        summary="Create an internship position (UIL Admin)",
        request=PositionWriteSerializer,
        responses={201: PositionSerializer},
    )
    def post(self, request):
        serializer = PositionWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        position = create_position(
            request.user, serializer.validated_data, request=request
        )
        return Response(PositionSerializer(position).data, status=status.HTTP_201_CREATED)


class PositionDetailView(APIView):
    def get_permissions(self):
        if self.request.method == "PATCH":
            return [IsUILAdmin()]
        return [IsAuthenticated()]

    @extend_schema(
        tags=["Opportunities"],
        summary="Retrieve a position in the caller's scope",
        responses=PositionSerializer,
    )
    def get(self, request, pk):
        position = get_visible_position(request.user, pk)
        return Response(PositionSerializer(position).data)

    @extend_schema(
        tags=["Opportunities"],
        summary="Update position details (UIL Admin)",
        description=(
            "Company and status are immutable here; use retire/activate actions for status."
        ),
        request=PositionUpdateSerializer,
        responses={200: PositionSerializer},
    )
    def patch(self, request, pk):
        position = get_object_or_404(
            Position.objects.select_related("company", "created_by"), pk=pk
        )
        serializer = PositionUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        position = update_position(
            request.user, position, serializer.validated_data, request=request
        )
        return Response(PositionSerializer(position).data)


class PositionRetireView(APIView):
    permission_classes = [IsUILAdmin]

    @extend_schema(
        tags=["Opportunities"],
        summary="Retire an internship position",
        request=None,
        responses={200: PositionSerializer},
    )
    def post(self, request, pk):
        position = get_object_or_404(
            Position.objects.select_related("company", "created_by"), pk=pk
        )
        position = retire_position(request.user, position, request=request)
        return Response(PositionSerializer(position).data)


class PositionActivateView(APIView):
    permission_classes = [IsUILAdmin]

    @extend_schema(
        tags=["Opportunities"],
        summary="Activate (republish) a retired internship position",
        request=None,
        responses={200: PositionSerializer},
    )
    def post(self, request, pk):
        position = get_object_or_404(
            Position.objects.select_related("company", "created_by"), pk=pk
        )
        position = activate_position(request.user, position, request=request)
        return Response(PositionSerializer(position).data)
