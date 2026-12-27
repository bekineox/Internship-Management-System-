from django.urls import path

from .views import (
    PlacementCancelView,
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
]
