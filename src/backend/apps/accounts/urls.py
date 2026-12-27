from django.urls import path

from .views import (
    ChangePasswordView,
    CsrfCookieView,
    LoginView,
    LogoutView,
    MeView,
    UserDetailView,
    UserListCreateView,
    UserResetPasswordView,
)

auth_urlpatterns = [
    path("csrf/", CsrfCookieView.as_view(), name="auth-csrf"),
    path("login/", LoginView.as_view(), name="auth-login"),
    path("logout/", LogoutView.as_view(), name="auth-logout"),
    path("me/", MeView.as_view(), name="auth-me"),
    path("change-password/", ChangePasswordView.as_view(), name="auth-change-password"),
]

user_urlpatterns = [
    path("users/", UserListCreateView.as_view(), name="user-list-create"),
    path("users/<int:pk>/", UserDetailView.as_view(), name="user-detail"),
    path(
        "users/<int:pk>/reset-password/",
        UserResetPasswordView.as_view(),
        name="user-reset-password",
    ),
]
