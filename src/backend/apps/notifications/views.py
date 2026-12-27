"""In-app notification inbox endpoints (own notifications only)."""

from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.pagination import StandardPagination

from .models import Notification
from .selectors import (
    filter_notifications,
    get_visible_notification,
    notifications_visible_to,
)
from .serializers import NotificationReadAllResponseSerializer, NotificationSerializer
from .services import mark_all_notifications_read, mark_notification_read


class NotificationListView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Notifications"],
        summary="List the signed-in user's notifications",
        parameters=[
            OpenApiParameter(
                name="is_read",
                type=bool,
                location=OpenApiParameter.QUERY,
                description="Filter by read state (true/false).",
            ),
            OpenApiParameter(
                name="category",
                type=str,
                location=OpenApiParameter.QUERY,
                description="Filter by notification category (e.g., ELIGIBILITY).",
            ),
        ],
        responses=NotificationSerializer(many=True),
    )
    def get(self, request):
        queryset = notifications_visible_to(request.user)

        is_read = None
        raw_is_read = request.query_params.get("is_read")
        if raw_is_read is not None:
            lowered = raw_is_read.strip().lower()
            if lowered in {"true", "1"}:
                is_read = True
            elif lowered in {"false", "0"}:
                is_read = False
            else:
                raise ValidationError({"is_read": ["Use true or false."]})

        category = (request.query_params.get("category") or "").strip() or None
        if category and category not in Notification.Category.values:
            raise ValidationError({"category": ["Select a valid category."]})

        queryset = filter_notifications(queryset, is_read=is_read, category=category)

        paginator = StandardPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        serializer = NotificationSerializer(page, many=True)
        return paginator.get_paginated_response(serializer.data)


class NotificationReadView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Notifications"],
        summary="Mark one of the signed-in user's notifications as read",
        request=None,
        responses={200: NotificationSerializer},
    )
    def post(self, request, pk):
        notification = get_visible_notification(request.user, pk)
        notification = mark_notification_read(notification)
        return Response(NotificationSerializer(notification).data)


class NotificationReadAllView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Notifications"],
        summary="Mark all of the signed-in user's unread notifications as read",
        request=None,
        responses={200: NotificationReadAllResponseSerializer},
    )
    def post(self, request):
        updated = mark_all_notifications_read(request.user)
        return Response(
            {"detail": "All notifications marked as read.", "updated": updated},
            status=status.HTTP_200_OK,
        )
