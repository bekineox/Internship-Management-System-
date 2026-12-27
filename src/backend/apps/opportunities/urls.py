from django.urls import path

from .views import (
    PositionActivateView,
    PositionDetailView,
    PositionListCreateView,
    PositionRetireView,
)

position_urlpatterns = [
    path("positions/", PositionListCreateView.as_view(), name="position-list-create"),
    path("positions/<int:pk>/", PositionDetailView.as_view(), name="position-detail"),
    path("positions/<int:pk>/retire/", PositionRetireView.as_view(), name="position-retire"),
    path("positions/<int:pk>/activate/", PositionActivateView.as_view(), name="position-activate"),
]
