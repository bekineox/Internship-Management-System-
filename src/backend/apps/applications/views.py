"""Application endpoints: student submission/withdrawal/upload, coordinator review (FR-07..10)."""

from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.pagination import StandardPagination
from apps.common.query import parse_int_param
from apps.documents.serializers import DocumentSerializer
from apps.placements.serializers import PlacementSerializer

from .models import Application
from .selectors import (
    application_queryset,
    applications_visible_to,
    filter_applications,
    get_visible_application,
)
from .serializers import (
    AcceptanceLetterUploadSerializer,
    ApplicationCreateSerializer,
    ApplicationSerializer,
    ApproveApplicationSerializer,
    CancelApplicationSerializer,
    RejectApplicationSerializer,
    VerifyAcceptanceSerializer,
)
from .services import (
    approve_application,
    cancel_approved_application,
    regenerate_request_letter,
    reject_application,
    submit_application,
    upload_acceptance_letter,
    verify_acceptance,
    withdraw_application,
)


def _parse_status(request):
    raw = (request.query_params.get("status") or "").strip()
    if not raw:
        return None
    if raw not in Application.Status.values:
        raise ValidationError(
            {"status": [f"Select a valid status ({', '.join(Application.Status.values)})."]}
        )
    return raw


def _serialized_application(pk):
    return ApplicationSerializer(application_queryset().get(pk=pk)).data


class ApplicationListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Applications"],
        summary="List/filter applications in the caller's scope",
        description=(
            "Students see their own applications, Coordinators see applications of students "
            "in their department, UIL Admin sees all. Advisors and Supervisors have no "
            "application access."
        ),
        parameters=[
            OpenApiParameter(
                name="status",
                type=str,
                location=OpenApiParameter.QUERY,
                description="Filter by status (PENDING, APPROVED, REJECTED, PLACED, CANCELLED).",
            ),
            OpenApiParameter(
                name="position",
                type=int,
                location=OpenApiParameter.QUERY,
                description="Filter by position id.",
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
                description="Search student number/name/username, position title, company name.",
            ),
        ],
        responses=ApplicationSerializer(many=True),
    )
    def get(self, request):
        queryset = applications_visible_to(request.user)
        queryset = filter_applications(
            queryset,
            status=_parse_status(request),
            position=parse_int_param(request.query_params, "position"),
            company=parse_int_param(request.query_params, "company"),
            search=(request.query_params.get("search") or "").strip(),
        )
        paginator = StandardPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        return paginator.get_paginated_response(ApplicationSerializer(page, many=True).data)

    @extend_schema(
        tags=["Applications"],
        summary="Submit an internship application (Student)",
        request=ApplicationCreateSerializer,
        responses={201: ApplicationSerializer},
    )
    def post(self, request):
        serializer = ApplicationCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        application = submit_application(
            request.user,
            serializer.validated_data["position"],
            request=request,
        )
        return Response(
            _serialized_application(application.pk),
            status=status.HTTP_201_CREATED,
        )


class ApplicationDetailView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Applications"],
        summary="Retrieve an application in the caller's scope",
        responses=ApplicationSerializer,
    )
    def get(self, request, pk):
        application = get_visible_application(request.user, pk)
        return Response(ApplicationSerializer(application).data)


class ApplicationApproveView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Applications"],
        summary="Approve a pending application and generate the request letter (Coordinator)",
        request=ApproveApplicationSerializer,
        responses={200: ApplicationSerializer},
    )
    def post(self, request, pk):
        serializer = ApproveApplicationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        application = approve_application(
            request.user,
            pk,
            note=serializer.validated_data.get("note", ""),
            request=request,
        )
        return Response(_serialized_application(application.pk))


class ApplicationRejectView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Applications"],
        summary="Reject a pending application with a reason (Coordinator)",
        request=RejectApplicationSerializer,
        responses={200: ApplicationSerializer},
    )
    def post(self, request, pk):
        serializer = RejectApplicationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        application = reject_application(
            request.user,
            pk,
            note=serializer.validated_data["note"],
            request=request,
        )
        return Response(_serialized_application(application.pk))


class ApplicationWithdrawView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Applications"],
        summary="Withdraw a pending application (owning Student)",
        request=None,
        responses={200: ApplicationSerializer},
    )
    def post(self, request, pk):
        application = withdraw_application(request.user, pk, request=request)
        return Response(_serialized_application(application.pk))


class ApplicationCancelView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Applications"],
        summary="Cancel an approved application before placement (Coordinator)",
        description=(
            "Releases the reserved slot. Blocked once a placement record exists; cancel the "
            "placement instead."
        ),
        request=CancelApplicationSerializer,
        responses={200: ApplicationSerializer},
    )
    def post(self, request, pk):
        serializer = CancelApplicationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        application = cancel_approved_application(
            request.user,
            pk,
            note=serializer.validated_data["note"],
            request=request,
        )
        return Response(_serialized_application(application.pk))


class ApplicationRequestLetterView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Applications"],
        summary="Regenerate the request letter for an approved/placed application (Coordinator)",
        request=None,
        responses={201: DocumentSerializer},
    )
    def post(self, request, pk):
        document = regenerate_request_letter(request.user, pk, request=request)
        return Response(DocumentSerializer(document).data, status=status.HTTP_201_CREATED)


class ApplicationAcceptanceLetterView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    @extend_schema(
        tags=["Applications"],
        summary="Upload a company acceptance letter for an approved application (Student)",
        request=AcceptanceLetterUploadSerializer,
        responses={201: DocumentSerializer},
    )
    def post(self, request, pk):
        serializer = AcceptanceLetterUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        document = upload_acceptance_letter(
            request.user,
            pk,
            serializer.validated_data["file"],
            request=request,
        )
        return Response(DocumentSerializer(document).data, status=status.HTTP_201_CREATED)


class ApplicationVerifyAcceptanceView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Applications"],
        summary="Verify the acceptance letter and create the placement (Coordinator)",
        request=VerifyAcceptanceSerializer,
        responses={201: PlacementSerializer},
    )
    def post(self, request, pk):
        serializer = VerifyAcceptanceSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        placement = verify_acceptance(
            request.user,
            pk,
            start_date=serializer.validated_data["start_date"],
            end_date=serializer.validated_data["end_date"],
            request=request,
        )
        return Response(PlacementSerializer(placement).data, status=status.HTTP_201_CREATED)
