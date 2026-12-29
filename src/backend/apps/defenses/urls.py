from django.urls import path

from .views import (
    DefenseCancelView,
    DefenseCompleteView,
    DefenseDetailView,
    DefenseListView,
    PlacementDefenseScheduleView,
)

defense_urlpatterns = [
    path(
        "placements/<int:pk>/defenses/",
        PlacementDefenseScheduleView.as_view(),
        name="placement-defense-schedule",
    ),
    path("defenses/", DefenseListView.as_view(), name="defense-list"),
    path("defenses/<int:pk>/", DefenseDetailView.as_view(), name="defense-detail"),
    path(
        "defenses/<int:pk>/complete/",
        DefenseCompleteView.as_view(),
        name="defense-complete",
    ),
    path(
        "defenses/<int:pk>/cancel/",
        DefenseCancelView.as_view(),
        name="defense-cancel",
    ),
]
