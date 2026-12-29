from django.urls import path

from .views import (
    ChangeRequestCoordinatorDecisionView,
    ChangeRequestDetailView,
    ChangeRequestListView,
    ChangeRequestUILDecisionView,
    ChangeRequestWithdrawView,
    PlacementAdvisorAssignmentListView,
    PlacementAdvisorAssignView,
    PlacementCancelView,
    PlacementChangeRequestCreateView,
    PlacementDetailView,
    PlacementEndorseView,
    PlacementListView,
)

placement_urlpatterns = [
    path("placements/", PlacementListView.as_view(), name="placement-list"),
    path("placements/<int:pk>/", PlacementDetailView.as_view(), name="placement-detail"),
    path(
        "placements/<int:pk>/endorse/",
        PlacementEndorseView.as_view(),
        name="placement-endorse",
    ),
    path(
        "placements/<int:pk>/cancel/",
        PlacementCancelView.as_view(),
        name="placement-cancel",
    ),
    path(
        "placements/<int:pk>/advisor/",
        PlacementAdvisorAssignView.as_view(),
        name="placement-advisor-assign",
    ),
    path(
        "placements/<int:pk>/advisor-assignments/",
        PlacementAdvisorAssignmentListView.as_view(),
        name="placement-advisor-assignments",
    ),
    path(
        "placements/<int:pk>/change-requests/",
        PlacementChangeRequestCreateView.as_view(),
        name="placement-change-request-create",
    ),
    path(
        "change-requests/",
        ChangeRequestListView.as_view(),
        name="change-request-list",
    ),
    path(
        "change-requests/<int:pk>/",
        ChangeRequestDetailView.as_view(),
        name="change-request-detail",
    ),
    path(
        "change-requests/<int:pk>/coordinator-decision/",
        ChangeRequestCoordinatorDecisionView.as_view(),
        name="change-request-coordinator-decision",
    ),
    path(
        "change-requests/<int:pk>/uil-decision/",
        ChangeRequestUILDecisionView.as_view(),
        name="change-request-uil-decision",
    ),
    path(
        "change-requests/<int:pk>/withdraw/",
        ChangeRequestWithdrawView.as_view(),
        name="change-request-withdraw",
    ),
]
