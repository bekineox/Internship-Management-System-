"""Session-authentication and user-management API endpoints."""

from django.contrib.auth import update_session_auth_hash
from django.middleware.csrf import get_token
from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.authentication import SessionAuthentication
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.pagination import StandardPagination
from apps.common.permissions import IsUILAdmin, IsUILAdminOrCoordinator

from .models import User
from .selectors import (
    filter_users,
    get_visible_user,
    user_queryset,
    users_visible_to,
)
from .serializers import (
    ChangePasswordSerializer,
    DetailSerializer,
    LoginSerializer,
    TemporaryPasswordResponseSerializer,
    UserCreateResponseSerializer,
    UserCreateSerializer,
    UserSerializer,
    UserUpdateSerializer,
)
from .services import (
    authenticate_user,
    change_password,
    create_user_account,
    logout_user,
    reset_user_password,
    update_user_account,
)
from .throttles import LoginIPThrottle, LoginUsernameThrottle


def _django_request(request):
    return getattr(request, "_request", request)


@method_decorator(ensure_csrf_cookie, name="dispatch")
class CsrfCookieView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(
        tags=["Auth"],
        summary="Obtain a CSRF cookie",
        description=(
            "Sets the non-HttpOnly `csrftoken` cookie. Clients echo it in the "
            "`X-CSRFToken` header on unsafe requests."
        ),
        responses={200: DetailSerializer},
        auth=[],
    )
    def get(self, request):
        get_token(request)
        return Response({"detail": "CSRF cookie set."})


class LoginView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [LoginIPThrottle, LoginUsernameThrottle]

    @extend_schema(
        tags=["Auth"],
        summary="Sign in with username and password",
        description=(
            "Requires a valid CSRF token. On success starts a server-side session and sets "
            "the HttpOnly session cookie. No JWT or token is returned."
        ),
        request=LoginSerializer,
        responses={200: UserSerializer, 400: OpenApiTypes.OBJECT},
        auth=[],
    )
    def post(self, request):
        # SessionAuthentication normally skips CSRF for anonymous callers; enforce explicitly
        # so login itself cannot be triggered cross-site without the CSRF token.
        SessionAuthentication().enforce_csrf(request)

        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = authenticate_user(
            request,
            username=serializer.validated_data["username"],
            password=serializer.validated_data["password"],
        )
        if user is None:
            return Response(
                {"detail": "Invalid username or password."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        response = Response(UserSerializer(user).data, status=status.HTTP_200_OK)
        response["Cache-Control"] = "no-store"
        return response


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(tags=["Auth"], summary="Sign out", request=None, responses={204: None})
    def post(self, request):
        logout_user(request, request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(tags=["Auth"], summary="Current signed-in account", responses=UserSerializer)
    def get(self, request):
        user = user_queryset().get(pk=request.user.pk)
        return Response(UserSerializer(user).data)


class ChangePasswordView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Auth"],
        summary="Change own password",
        description=(
            "Required on first sign-in (FR-01) and available at any time. Requires the "
            "current password and a new password that passes Django password validators."
        ),
        request=ChangePasswordSerializer,
        responses={200: DetailSerializer},
    )
    def post(self, request):
        serializer = ChangePasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        change_password(
            request.user,
            current_password=serializer.validated_data["current_password"],
            new_password=serializer.validated_data["new_password"],
            request=request,
        )
        update_session_auth_hash(_django_request(request), request.user)
        return Response(
            {"detail": "Password updated successfully.", "must_change_password": False}
        )


class UserListCreateView(APIView):
    permission_classes = [IsUILAdminOrCoordinator]

    @extend_schema(
        tags=["Users"],
        summary="List accounts in the caller's scope",
        responses=UserSerializer(many=True),
    )
    def get(self, request):
        queryset = users_visible_to(request.user)

        role = request.query_params.get("role")
        if role and role not in User.Role.values:
            raise ValidationError({"role": ["Select a valid role."]})

        is_active = None
        raw_active = request.query_params.get("is_active")
        if raw_active is not None:
            lowered = raw_active.strip().lower()
            if lowered in {"true", "1"}:
                is_active = True
            elif lowered in {"false", "0"}:
                is_active = False
            else:
                raise ValidationError({"is_active": ["Use true or false."]})

        search = request.query_params.get("search", "").strip()
        queryset = filter_users(queryset, role=role, is_active=is_active, search=search)

        paginator = StandardPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        serializer = UserSerializer(page, many=True)
        return paginator.get_paginated_response(serializer.data)

    @extend_schema(
        tags=["Users"],
        summary="Create an account with a one-time temporary password",
        description=(
            "UIL Admin may create any role. Coordinators may create only STUDENT and "
            "ADVISOR accounts in their own department. The temporary password is returned "
            "once and is never stored or shown again; the user must change it at first login."
        ),
        request=UserCreateSerializer,
        responses={201: UserCreateResponseSerializer},
    )
    def post(self, request):
        serializer = UserCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user, temporary_password = create_user_account(
            request.user, serializer.validated_data, request=request
        )
        user = user_queryset().get(pk=user.pk)
        response = Response(
            {"user": UserSerializer(user).data, "temporary_password": temporary_password},
            status=status.HTTP_201_CREATED,
        )
        response["Cache-Control"] = "no-store"
        return response


class UserDetailView(APIView):
    permission_classes = [IsUILAdminOrCoordinator]

    @extend_schema(
        tags=["Users"],
        summary="Retrieve an account in the caller's scope",
        responses=UserSerializer,
    )
    def get(self, request, pk):
        target = get_visible_user(request.user, pk)
        return Response(UserSerializer(target).data)

    @extend_schema(
        tags=["Users"],
        summary="Update name, email, active status, or supervisor company binding",
        description=(
            "Role and username are immutable after creation. UIL Admin may also change a "
            "supervisor's company/job_title binding; binding fields are rejected for other roles."
        ),
        request=UserUpdateSerializer,
        responses={200: UserSerializer},
    )
    def patch(self, request, pk):
        target = get_visible_user(request.user, pk)
        serializer = UserUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        update_user_account(request.user, target, serializer.validated_data, request=request)
        target = user_queryset().get(pk=target.pk)
        return Response(UserSerializer(target).data)


class UserResetPasswordView(APIView):
    permission_classes = [IsUILAdmin]

    @extend_schema(
        tags=["Users"],
        summary="Issue a new temporary password",
        request=None,
        responses={200: TemporaryPasswordResponseSerializer},
    )
    def post(self, request, pk):
        target = get_object_or_404(user_queryset(), pk=pk)
        temporary_password = reset_user_password(request.user, target, request=request)
        response = Response(
            {
                "detail": "Temporary password issued. The user must change it at next sign-in.",
                "temporary_password": temporary_password,
            }
        )
        response["Cache-Control"] = "no-store"
        return response
