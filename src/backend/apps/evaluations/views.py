"""Mid-term check-in endpoints (FR-14, A-36)."""

from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.pagination import StandardPagination
from apps.common.query import parse_date_param, parse_int_param

from .selectors import (
    filter_midterm_evaluations,
    get_visible_midterm_evaluation,
    midterm_evaluation_queryset,
    midterm_evaluations_visible_to,
)
from .serializers import (
    MidTermEvaluationCreateSerializer,
    MidTermEvaluationSerializer,
)
from .services import create_midterm_evaluation


def _serialized(pk):
    return MidTermEvaluationSerializer(midterm_evaluation_queryset().get(pk=pk)).data


class MidTermEvaluationListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Evaluations"],
        summary="List/filter mid-term check-in notes in the caller's scope",
        parameters=[
            OpenApiParameter(
                name="placement",
                type=int,
                location=OpenApiParameter.QUERY,
                description="Filter by placement id.",
            ),
            OpenApiParameter(
                name="date_from",
                type=str,
                location=OpenApiParameter.QUERY,
                description="Filter evaluation_date >= date (YYYY-MM-DD).",
            ),
            OpenApiParameter(
                name="date_to",
                type=str,
                location=OpenApiParameter.QUERY,
                description="Filter evaluation_date <= date (YYYY-MM-DD).",
            ),
        ],
        responses=MidTermEvaluationSerializer(many=True),
    )
    def get(self, request):
        queryset = filter_midterm_evaluations(
            midterm_evaluations_visible_to(request.user),
            placement=parse_int_param(request.query_params, "placement"),
            date_from=parse_date_param(request.query_params, "date_from"),
            date_to=parse_date_param(request.query_params, "date_to"),
        )
        paginator = StandardPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        return paginator.get_paginated_response(
            MidTermEvaluationSerializer(page, many=True).data
        )

    @extend_schema(
        tags=["Evaluations"],
        summary="Add a mid-term check-in note (currently assigned Advisor)",
        request=MidTermEvaluationCreateSerializer,
        responses={201: MidTermEvaluationSerializer},
    )
    def post(self, request):
        serializer = MidTermEvaluationCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        evaluation = create_midterm_evaluation(
            request.user,
            placement_id=data["placement"],
            evaluation_date=data["evaluation_date"],
            comments=data["comments"],
            request=request,
        )
        return Response(_serialized(evaluation.pk), status=201)


class MidTermEvaluationDetailView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Evaluations"],
        summary="Retrieve a mid-term check-in note in the caller's scope",
        responses=MidTermEvaluationSerializer,
    )
    def get(self, request, pk):
        evaluation = get_visible_midterm_evaluation(request.user, pk)
        return Response(MidTermEvaluationSerializer(evaluation).data)
