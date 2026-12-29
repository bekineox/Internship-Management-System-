from django.urls import path

from .views import (
    FinalGradeDetailView,
    FinalGradeListView,
    PlacementFinalGradeFinalizeView,
    PlacementFinalGradeProposeView,
    PlacementFinalGradeProvisionalView,
)

grading_urlpatterns = [
    path(
        "placements/<int:pk>/final-grade/provisional/",
        PlacementFinalGradeProvisionalView.as_view(),
        name="placement-final-grade-provisional",
    ),
    path(
        "placements/<int:pk>/final-grade/propose/",
        PlacementFinalGradeProposeView.as_view(),
        name="placement-final-grade-propose",
    ),
    path(
        "placements/<int:pk>/final-grade/finalize/",
        PlacementFinalGradeFinalizeView.as_view(),
        name="placement-final-grade-finalize",
    ),
    path("final-grades/", FinalGradeListView.as_view(), name="final-grade-list"),
    path(
        "final-grades/<int:pk>/",
        FinalGradeDetailView.as_view(),
        name="final-grade-detail",
    ),
]
