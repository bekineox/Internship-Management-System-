"""Evaluation endpoints: mid-term notes, criteria and supervisor evaluations
(FR-14, FR-16, A-36..A-38)."""

from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.pagination import StandardPagination
from apps.common.permissions import IsSupervisor, IsUILAdmin
from apps.common.query import parse_bool_param, parse_date_param, parse_int_param

from .models import SupervisorEvaluation
from .selectors import (
    evaluation_criteria_visible_to,
    filter_evaluation_criteria,
    filter_midterm_evaluations,
    filter_supervisor_evaluations,
    get_visible_evaluation_criterion,
    get_visible_midterm_evaluation,
    get_visible_supervisor_evaluation,
    midterm_evaluation_queryset,
    midterm_evaluations_visible_to,
    supervisor_evaluation_queryset,
    supervisor_evaluations_visible_to,
)
from .serializers import (
    EvaluationCriterionSerializer,
    MidTermEvaluationCreateSerializer,
    MidTermEvaluationSerializer,
    SupervisorEvaluationCreateSerializer,
    SupervisorEvaluationSerializer,
    SupervisorEvaluationUpdateSerializer,
)
from .services import (
    create_evaluation_criterion,
    create_midterm_evaluation,
    create_supervisor_evaluation,
    submit_supervisor_evaluation,
    update_evaluation_criterion,
    update_supervisor_evaluation,
)


def _serialized(pk):
    return MidTermEvaluationSerializer(midterm_evaluation_queryset().get(pk=pk)).data


def _serialized_supervisor_evaluation(pk):
    return SupervisorEvaluationSerializer(supervisor_evaluation_queryset().get(pk=pk)).data


def _parse_evaluation_status(request):
    raw = (request.query_params.get("status") or "").strip()
    if not raw:
        return None
    if raw not in SupervisorEvaluation.Status.values:
        raise ValidationError(
            {
                "status": [
                    "Select a valid status "
                    f"({', '.join(SupervisorEvaluation.Status.values)})."
                ]
            }
        )
    return raw


# ---------------------------------------------------------------------------
# Evaluation criteria master data (A-02, A-37)
# ---------------------------------------------------------------------------


class EvaluationCriterionListCreateView(APIView):
    def get_permissions(self):
        if self.request.method == "POST":
            return [IsUILAdmin()]
        return [IsAuthenticated()]

    @extend_schema(
        tags=["Evaluations"],
        summary="List/filter evaluation criteria",
        description=(
            "Readable by UIL Admin, Coordinators, Advisors and Supervisors (Students 403)."
        ),
        parameters=[
            OpenApiParameter(
                name="is_active",
                type=bool,
                location=OpenApiParameter.QUERY,
                description="Filter by active flag (true/false).",
            ),
            OpenApiParameter(
                name="search",
                type=str,
                location=OpenApiParameter.QUERY,
                description="Search code, name or description.",
            ),
        ],
        responses=EvaluationCriterionSerializer(many=True),
    )
    def get(self, request):
        queryset = filter_evaluation_criteria(
            evaluation_criteria_visible_to(request.user),
            is_active=parse_bool_param(request.query_params, "is_active"),
            search=(request.query_params.get("search") or "").strip(),
        )
        paginator = StandardPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        return paginator.get_paginated_response(
            EvaluationCriterionSerializer(page, many=True).data
        )

    @extend_schema(
        tags=["Evaluations"],
        summary="Create an evaluation criterion (UIL Admin)",
        request=EvaluationCriterionSerializer,
        responses={201: EvaluationCriterionSerializer},
    )
    def post(self, request):
        serializer = EvaluationCriterionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        criterion = create_evaluation_criterion(
            request.user, dict(serializer.validated_data), request=request
        )
        return Response(EvaluationCriterionSerializer(criterion).data, status=201)


class EvaluationCriterionDetailView(APIView):
    def get_permissions(self):
        if self.request.method == "PATCH":
            return [IsUILAdmin()]
        return [IsAuthenticated()]

    @extend_schema(
        tags=["Evaluations"],
        summary="Retrieve an evaluation criterion",
        responses=EvaluationCriterionSerializer,
    )
    def get(self, request, pk):
        criterion = get_visible_evaluation_criterion(request.user, pk)
        return Response(EvaluationCriterionSerializer(criterion).data)

    @extend_schema(
        tags=["Evaluations"],
        summary="Update an evaluation criterion (UIL Admin)",
        request=EvaluationCriterionSerializer,
        responses=EvaluationCriterionSerializer,
    )
    def patch(self, request, pk):
        criterion = get_visible_evaluation_criterion(request.user, pk)
        serializer = EvaluationCriterionSerializer(
            criterion, data=request.data, partial=True
        )
        serializer.is_valid(raise_exception=True)
        criterion = update_evaluation_criterion(
            request.user,
            criterion,
            dict(serializer.validated_data),
            request=request,
        )
        return Response(EvaluationCriterionSerializer(criterion).data)


# ---------------------------------------------------------------------------
# Supervisor evaluations (FR-16, A-38)
# ---------------------------------------------------------------------------


class SupervisorEvaluationListCreateView(APIView):
    def get_permissions(self):
        if self.request.method == "POST":
            return [IsSupervisor()]
        return [IsAuthenticated()]

    @extend_schema(
        tags=["Evaluations"],
        summary="List/filter supervisor evaluations in the caller's scope",
        description=(
            "Supervisors see their own forms (draft and submitted). Students, Advisors, "
            "Coordinators and UIL Admin see submitted forms in their scope only."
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
                description="Filter by status (DRAFT, SUBMITTED).",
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
        responses=SupervisorEvaluationSerializer(many=True),
    )
    def get(self, request):
        queryset = filter_supervisor_evaluations(
            supervisor_evaluations_visible_to(request.user),
            placement=parse_int_param(request.query_params, "placement"),
            status=_parse_evaluation_status(request),
            date_from=parse_date_param(request.query_params, "date_from"),
            date_to=parse_date_param(request.query_params, "date_to"),
        )
        paginator = StandardPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        return paginator.get_paginated_response(
            SupervisorEvaluationSerializer(page, many=True).data
        )

    @extend_schema(
        tags=["Evaluations"],
        summary="Create a supervisor evaluation draft (Supervisor)",
        request=SupervisorEvaluationCreateSerializer,
        responses={status.HTTP_201_CREATED: SupervisorEvaluationSerializer},
    )
    def post(self, request):
        serializer = SupervisorEvaluationCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        evaluation = create_supervisor_evaluation(
            request.user,
            placement_id=data["placement"],
            evaluation_date=data.get("evaluation_date"),
            comments=data.get("comments", ""),
            scores=data.get("scores") if "scores" in data else None,
            request=request,
        )
        return Response(
            _serialized_supervisor_evaluation(evaluation.pk), status=201
        )


class SupervisorEvaluationDetailView(APIView):
    def get_permissions(self):
        if self.request.method == "PATCH":
            return [IsSupervisor()]
        return [IsAuthenticated()]

    @extend_schema(
        tags=["Evaluations"],
        summary="Retrieve a supervisor evaluation in the caller's scope",
        responses=SupervisorEvaluationSerializer,
    )
    def get(self, request, pk):
        evaluation = get_visible_supervisor_evaluation(request.user, pk)
        return Response(SupervisorEvaluationSerializer(evaluation).data)

    @extend_schema(
        tags=["Evaluations"],
        summary="Update a draft supervisor evaluation (owning Supervisor)",
        request=SupervisorEvaluationUpdateSerializer,
        responses=SupervisorEvaluationSerializer,
    )
    def patch(self, request, pk):
        serializer = SupervisorEvaluationUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        evaluation = update_supervisor_evaluation(
            request.user,
            pk,
            data=dict(serializer.validated_data),
            request=request,
        )
        return Response(_serialized_supervisor_evaluation(evaluation.pk))


class SupervisorEvaluationSubmitView(APIView):
    permission_classes = [IsSupervisor]

    @extend_schema(
        tags=["Evaluations"],
        summary="Submit and lock a supervisor evaluation (owning Supervisor)",
        request=None,
        responses=SupervisorEvaluationSerializer,
    )
    def post(self, request, pk):
        evaluation = submit_supervisor_evaluation(request.user, pk, request=request)
        return Response(_serialized_supervisor_evaluation(evaluation.pk))


# ---------------------------------------------------------------------------
# Mid-term check-ins (FR-14, A-36)
# ---------------------------------------------------------------------------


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
