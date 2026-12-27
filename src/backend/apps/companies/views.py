"""Host-organization master-data endpoints (FR-04)."""

from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.pagination import StandardPagination
from apps.common.permissions import IsUILAdmin
from apps.common.query import parse_bool_param

from .models import Company
from .selectors import (
    companies_visible_to,
    filter_companies,
    get_visible_company,
)
from .serializers import CompanySerializer
from .services import create_company, update_company


class CompanyListCreateView(APIView):
    def get_permissions(self):
        if self.request.method == "POST":
            return [IsUILAdmin()]
        return [IsAuthenticated()]

    @extend_schema(
        tags=["Master Data"],
        summary="List host organizations in the caller's scope",
        parameters=[
            OpenApiParameter(
                name="is_active",
                type=bool,
                location=OpenApiParameter.QUERY,
                description="Filter by active state (true/false).",
            ),
            OpenApiParameter(
                name="organization_type",
                type=str,
                location=OpenApiParameter.QUERY,
                description="Filter by organization type (PRIVATE, GOVERNMENT, NGO, OTHER).",
            ),
            OpenApiParameter(
                name="industry",
                type=str,
                location=OpenApiParameter.QUERY,
                description="Case-insensitive industry filter.",
            ),
            OpenApiParameter(
                name="location",
                type=str,
                location=OpenApiParameter.QUERY,
                description="Case-insensitive location filter.",
            ),
            OpenApiParameter(
                name="search",
                type=str,
                location=OpenApiParameter.QUERY,
                description="Search name, industry, location, or contact details.",
            ),
        ],
        responses=CompanySerializer(many=True),
    )
    def get(self, request):
        queryset = companies_visible_to(request.user)

        organization_type = (request.query_params.get("organization_type") or "").strip()
        if organization_type and organization_type not in Company.OrganizationType.values:
            raise ValidationError({"organization_type": ["Select a valid organization type."]})

        queryset = filter_companies(
            queryset,
            is_active=parse_bool_param(request.query_params, "is_active"),
            organization_type=organization_type or None,
            industry=(request.query_params.get("industry") or "").strip(),
            location=(request.query_params.get("location") or "").strip(),
            search=(request.query_params.get("search") or "").strip(),
        )

        paginator = StandardPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        return paginator.get_paginated_response(CompanySerializer(page, many=True).data)

    @extend_schema(
        tags=["Master Data"],
        summary="Create a host organization",
        request=CompanySerializer,
        responses={201: CompanySerializer},
    )
    def post(self, request):
        serializer = CompanySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        company = create_company(request.user, serializer.validated_data, request=request)
        return Response(CompanySerializer(company).data, status=status.HTTP_201_CREATED)


class CompanyDetailView(APIView):
    def get_permissions(self):
        if self.request.method == "PATCH":
            return [IsUILAdmin()]
        return [IsAuthenticated()]

    @extend_schema(
        tags=["Master Data"],
        summary="Retrieve a host organization in the caller's scope",
        responses=CompanySerializer,
    )
    def get(self, request, pk):
        company = get_visible_company(request.user, pk)
        return Response(CompanySerializer(company).data)

    @extend_schema(
        tags=["Master Data"],
        summary="Update or deactivate/reactivate a host organization",
        request=CompanySerializer,
        responses={200: CompanySerializer},
    )
    def patch(self, request, pk):
        company = get_visible_company(request.user, pk)
        serializer = CompanySerializer(instance=company, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        company = update_company(
            request.user, company, serializer.validated_data, request=request
        )
        return Response(CompanySerializer(company).data)
