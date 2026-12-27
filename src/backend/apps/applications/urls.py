from django.urls import path

from .views import (
    ApplicationAcceptanceLetterView,
    ApplicationApproveView,
    ApplicationCancelView,
    ApplicationDetailView,
    ApplicationListCreateView,
    ApplicationRejectView,
    ApplicationRequestLetterView,
    ApplicationVerifyAcceptanceView,
    ApplicationWithdrawView,
)

application_urlpatterns = [
    path("applications/", ApplicationListCreateView.as_view(), name="application-list-create"),
    path("applications/<int:pk>/", ApplicationDetailView.as_view(), name="application-detail"),
    path(
        "applications/<int:pk>/approve/",
        ApplicationApproveView.as_view(),
        name="application-approve",
    ),
    path(
        "applications/<int:pk>/reject/",
        ApplicationRejectView.as_view(),
        name="application-reject",
    ),
    path(
        "applications/<int:pk>/withdraw/",
        ApplicationWithdrawView.as_view(),
        name="application-withdraw",
    ),
    path(
        "applications/<int:pk>/cancel/",
        ApplicationCancelView.as_view(),
        name="application-cancel",
    ),
    path(
        "applications/<int:pk>/request-letter/",
        ApplicationRequestLetterView.as_view(),
        name="application-request-letter",
    ),
    path(
        "applications/<int:pk>/acceptance-letter/",
        ApplicationAcceptanceLetterView.as_view(),
        name="application-acceptance-letter",
    ),
    path(
        "applications/<int:pk>/verify-acceptance/",
        ApplicationVerifyAcceptanceView.as_view(),
        name="application-verify-acceptance",
    ),
]
