"""Department and academic-program master-data endpoints (FR-03 / scoping)."""

from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.pagination import StandardPagination
from apps.common.permissions import IsMasterDataReader, IsUILAdmin
from apps.common.query import parse_bool_param, parse_int_param

from .selectors import (
    departments_visible_to,
    filter_departments,
    filter_programs,
    get_visible_department,
    get_visible_program,
    programs_visible_to,
)
from .serializers import AcademicProgramSerializer, DepartmentSerializer
from .services import (
    create_department,
    create_program,
    update_department,
    update_program,
)


class DepartmentListCreateView(APIView):
    def get_permissions(self):
        if self.request.method == "POST":
            return [IsUILAdmin()]
        return [IsMasterDataReader()]

    @extend_schema(
        tags=["Master Data"],
        summary="List departments in the caller's scope",
        parameters=[
            OpenApiParameter(
                name="is_active",
                type=bool,
                location=OpenApiParameter.QUERY,
                description="Filter by active state (true/false).",
            ),
            OpenApiParameter(
                name="search",
                type=str,
                location=OpenApiParameter.QUERY,
                description="Search name, code, or description.",
            ),
        ],
        responses=DepartmentSerializer(many=True),
    )
    def get(self, request):
        queryset = departments_visible_to(request.user)
        queryset = filter_departments(
            queryset,
            is_active=parse_bool_param(request.query_params, "is_active"),
            search=(request.query_params.get("search") or "").strip(),
        )
        paginator = StandardPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        return paginator.get_paginated_response(DepartmentSerializer(page, many=True).data)

    @extend_schema(
        tags=["Master Data"],
        summary="Create a department",
        request=DepartmentSerializer,
        responses={201: DepartmentSerializer},
    )
    def post(self, request):
        serializer = DepartmentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        department = create_department(
            request.user, serializer.validated_data, request=request
        )
        return Response(DepartmentSerializer(department).data, status=status.HTTP_201_CREATED)


class DepartmentDetailView(APIView):
    def get_permissions(self):
        if self.request.method == "PATCH":
            return [IsUILAdmin()]
        return [IsMasterDataReader()]

    @extend_schema(
        tags=["Master Data"],
        summary="Retrieve a department in the caller's scope",
        responses=DepartmentSerializer,
    )
    def get(self, request, pk):
        department = get_visible_department(request.user, pk)
        return Response(DepartmentSerializer(department).data)

    @extend_schema(
        tags=["Master Data"],
        summary="Update or deactivate/reactivate a department",
        request=DepartmentSerializer,
        responses={200: DepartmentSerializer},
    )
    def patch(self, request, pk):
        department = get_visible_department(request.user, pk)
        serializer = DepartmentSerializer(
            instance=department, data=request.data, partial=True
        )
        serializer.is_valid(raise_exception=True)
        department = update_department(
            request.user, department, serializer.validated_data, request=request
        )
        return Response(DepartmentSerializer(department).data)


class ProgramListCreateView(APIView):
    def get_permissions(self):
        if self.request.method == "POST":
            return [IsUILAdmin()]
        return [IsMasterDataReader()]

    @extend_schema(
        tags=["Master Data"],
        summary="List academic programs in the caller's scope",
        parameters=[
            OpenApiParameter(
                name="department",
                type=int,
                location=OpenApiParameter.QUERY,
                description="Filter by department id.",
            ),
            OpenApiParameter(
                name="is_active",
                type=bool,
                location=OpenApiParameter.QUERY,
                description="Filter by active state (true/false).",
            ),
            OpenApiParameter(
                name="search",
                type=str,
                location=OpenApiParameter.QUERY,
                description="Search program name/code or department name/code.",
            ),
        ],
        responses=AcademicProgramSerializer(many=True),
    )
    def get(self, request):
        queryset = programs_visible_to(request.user)
        queryset = filter_programs(
            queryset,
            department=parse_int_param(request.query_params, "department"),
            is_active=parse_bool_param(request.query_params, "is_active"),
            search=(request.query_params.get("search") or "").strip(),
        )
        paginator = StandardPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        return paginator.get_paginated_response(AcademicProgramSerializer(page, many=True).data)

    @extend_schema(
        tags=["Master Data"],
        summary="Create an academic program",
        request=AcademicProgramSerializer,
        responses={201: AcademicProgramSerializer},
    )
    def post(self, request):
        serializer = AcademicProgramSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        program = create_program(request.user, serializer.validated_data, request=request)
        return Response(
            AcademicProgramSerializer(program).data, status=status.HTTP_201_CREATED
        )


class ProgramDetailView(APIView):
    def get_permissions(self):
        if self.request.method == "PATCH":
            return [IsUILAdmin()]
        return [IsMasterDataReader()]

    @extend_schema(
        tags=["Master Data"],
        summary="Retrieve an academic program in the caller's scope",
        responses=AcademicProgramSerializer,
    )
    def get(self, request, pk):
        program = get_visible_program(request.user, pk)
        return Response(AcademicProgramSerializer(program).data)

    @extend_schema(
        tags=["Master Data"],
        summary="Update or deactivate/reactivate an academic program",
        request=AcademicProgramSerializer,
        responses={200: AcademicProgramSerializer},
    )
    def patch(self, request, pk):
        program = get_visible_program(request.user, pk)
        serializer = AcademicProgramSerializer(
            instance=program, data=request.data, partial=True
        )
        serializer.is_valid(raise_exception=True)
        program = update_program(
            request.user, program, serializer.validated_data, request=request
        )
        return Response(AcademicProgramSerializer(program).data)
