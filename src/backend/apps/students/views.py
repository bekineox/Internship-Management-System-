"""Student roster and coordinator eligibility-verification endpoints."""

from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Student
from apps.common.pagination import StandardPagination
from apps.common.permissions import (
    IsCoordinator,
    IsUILAdminOrCoordinator,
    IsUILAdminOrCoordinatorOrStudent,
)
from apps.common.query import parse_bool_param, parse_int_param

from .selectors import filter_students, get_visible_student, students_visible_to
from .serializers import EligibilityVerifySerializer, StudentSerializer
from .services import verify_student_eligibility


class StudentListView(APIView):
    permission_classes = [IsUILAdminOrCoordinator]

    @extend_schema(
        tags=["Students"],
        summary="List students in the caller's scope",
        description=(
            "UIL Admin sees all students; a Coordinator sees only students in their own "
            "department's programs."
        ),
        parameters=[
            OpenApiParameter(
                name="eligibility_status",
                type=str,
                location=OpenApiParameter.QUERY,
                description="Filter by PENDING, ELIGIBLE, or INELIGIBLE.",
            ),
            OpenApiParameter(
                name="program",
                type=int,
                location=OpenApiParameter.QUERY,
                description="Filter by academic program id.",
            ),
            OpenApiParameter(
                name="department",
                type=int,
                location=OpenApiParameter.QUERY,
                description="Filter by department id (UIL Admin; scoped for coordinators).",
            ),
            OpenApiParameter(
                name="academic_year",
                type=str,
                location=OpenApiParameter.QUERY,
                description="Filter by academic year label (e.g., 2019 E.C.).",
            ),
            OpenApiParameter(
                name="is_active",
                type=bool,
                location=OpenApiParameter.QUERY,
                description="Filter by the student's account active state (true/false).",
            ),
            OpenApiParameter(
                name="search",
                type=str,
                location=OpenApiParameter.QUERY,
                description="Search student number, full name, username, or email.",
            ),
        ],
        responses=StudentSerializer(many=True),
    )
    def get(self, request):
        queryset = students_visible_to(request.user)

        eligibility_status = (request.query_params.get("eligibility_status") or "").strip()
        if (
            eligibility_status
            and eligibility_status not in Student.EligibilityStatus.values
        ):
            raise ValidationError(
                {"eligibility_status": ["Select PENDING, ELIGIBLE, or INELIGIBLE."]}
            )

        queryset = filter_students(
            queryset,
            eligibility_status=eligibility_status or None,
            program=parse_int_param(request.query_params, "program"),
            department=parse_int_param(request.query_params, "department"),
            academic_year=(request.query_params.get("academic_year") or "").strip(),
            is_active=parse_bool_param(request.query_params, "is_active"),
            search=(request.query_params.get("search") or "").strip(),
        )

        paginator = StandardPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        return paginator.get_paginated_response(StudentSerializer(page, many=True).data)


class StudentDetailView(APIView):
    permission_classes = [IsUILAdminOrCoordinatorOrStudent]

    @extend_schema(
        tags=["Students"],
        summary="Retrieve a student in the caller's scope",
        description=(
            "UIL Admin sees any student; a Coordinator sees own-department students; a "
            "Student sees only their own record. Out-of-scope records return 404."
        ),
        responses=StudentSerializer,
    )
    def get(self, request, pk):
        student = get_visible_student(request.user, pk)
        return Response(StudentSerializer(student).data)


class StudentEligibilityView(APIView):
    permission_classes = [IsCoordinator]

    @extend_schema(
        tags=["Students"],
        summary="Verify or reclassify a student's internship eligibility",
        description=(
            "Department Coordinator only, for students in their own department. Sets "
            "ELIGIBLE or INELIGIBLE (INELIGIBLE requires a note), records verifier and "
            "timestamp, writes an audit entry, and notifies the student. Repeating the "
            "current status returns 400."
        ),
        request=EligibilityVerifySerializer,
        responses={200: StudentSerializer},
    )
    def post(self, request, pk):
        serializer = EligibilityVerifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        student = verify_student_eligibility(
            request.user,
            pk,
            status=serializer.validated_data["status"],
            note=serializer.validated_data.get("note", ""),
            request=request,
        )
        return Response(StudentSerializer(student).data, status=status.HTTP_200_OK)
