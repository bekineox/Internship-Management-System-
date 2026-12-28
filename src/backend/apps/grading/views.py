"""Final grade endpoints: provisional, propose, finalize, scoped reads (FR-19, FR-20, A-43)."""

from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.pagination import StandardPagination
from apps.common.query import parse_int_param

from .models import FinalGrade
from .selectors import (
    filter_final_grades,
    final_grade_queryset,
    final_grades_visible_to,
    get_visible_final_grade,
)
from .serializers import (
    FinalGradeProposeSerializer,
    FinalGradeProvisionalSerializer,
    FinalGradeSerializer,
)
from .services import (
    enter_provisional_grade,
    finalize_final_grade,
    propose_final_grade,
)


def _serialized_grade(placement_id):
    return FinalGradeSerializer(final_grade_queryset().get(pk=placement_id)).data


def _parse_status(request):
    raw = (request.query_params.get("status") or "").strip()
    if not raw:
        return None
    if raw not in FinalGrade.Status.values:
        raise ValidationError(
            {"status": [f"Select a valid status ({', '.join(FinalGrade.Status.values)})."]}
        )
    return raw


class PlacementFinalGradeProvisionalView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Grading"],
        summary="Enter/replace a provisional grade for an official placement",
        description=(
            "Department Coordinator or actively assigned Advisor; only while the "
            "placement is OFFICIAL, no FINALIZED grade exists, and no supervisor "
            "evaluation is SUBMITTED. Requires a non-empty reason. Provisional grades "
            "never complete the placement or issue a certificate."
        ),
        request=FinalGradeProvisionalSerializer,
        responses={200: FinalGradeSerializer},
    )
    def post(self, request, pk):
        serializer = FinalGradeProvisionalSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        grade = enter_provisional_grade(
            request.user,
            pk,
            letter_grade=serializer.validated_data["letter_grade"],
            numeric_score=serializer.validated_data.get("numeric_score"),
            remarks=serializer.validated_data.get("remarks", ""),
            provisional_reason=serializer.validated_data["provisional_reason"],
            request=request,
        )
        return Response(_serialized_grade(grade.pk))


class PlacementFinalGradeProposeView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Grading"],
        summary="Propose the final grade for an official placement (Advisor)",
        description=(
            "Actively assigned Academic Advisor only. Requires an OFFICIAL placement, "
            "a SUBMITTED supervisor evaluation, a final report, and no FINALIZED grade. "
            "Replaces any provisional/proposed values and clears provisional fields."
        ),
        request=FinalGradeProposeSerializer,
        responses={200: FinalGradeSerializer},
    )
    def post(self, request, pk):
        serializer = FinalGradeProposeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        grade = propose_final_grade(
            request.user,
            pk,
            letter_grade=serializer.validated_data["letter_grade"],
            numeric_score=serializer.validated_data.get("numeric_score"),
            remarks=serializer.validated_data.get("remarks", ""),
            request=request,
        )
        return Response(_serialized_grade(grade.pk))


class PlacementFinalGradeFinalizeView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Grading"],
        summary="Finalize a proposed grade, complete placement and issue certificate (Coordinator)",
        description=(
            "Department Coordinator only. Re-checks submitted supervisor evaluation, "
            "final report, late-report acknowledgement when late, latest completed "
            "defense PASSED, absence-failure F rule and OFFICIAL placement. Completes "
            "the placement and issues a unique completion certificate in one transaction."
        ),
        request=None,
        responses={200: FinalGradeSerializer},
    )
    def post(self, request, pk):
        grade = finalize_final_grade(request.user, pk, request=request)
        return Response(_serialized_grade(grade.pk))


class FinalGradeListView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Grading"],
        summary="List/filter final grades in the caller's scope",
        description=(
            "Students see their own grades, Advisors see placements with any assignment "
            "row for them, Coordinators see their department, UIL Admin sees all. "
            "Company Supervisors receive 403."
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
                description="Filter by status (PROVISIONAL, PROPOSED, FINALIZED).",
            ),
        ],
        responses=FinalGradeSerializer(many=True),
    )
    def get(self, request):
        queryset = filter_final_grades(
            final_grades_visible_to(request.user),
            placement=parse_int_param(request.query_params, "placement"),
            status=_parse_status(request),
        )
        paginator = StandardPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        return paginator.get_paginated_response(
            FinalGradeSerializer(page, many=True).data
        )


class FinalGradeDetailView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Grading"],
        summary="Retrieve the final grade for a placement in the caller's scope",
        responses=FinalGradeSerializer,
    )
    def get(self, request, pk):
        grade = get_visible_final_grade(request.user, pk)
        return Response(FinalGradeSerializer(grade).data)
