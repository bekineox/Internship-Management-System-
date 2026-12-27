from django.urls import path

from .views import MidTermEvaluationDetailView, MidTermEvaluationListCreateView

evaluation_urlpatterns = [
    path(
        "midterm-evaluations/",
        MidTermEvaluationListCreateView.as_view(),
        name="midterm-evaluation-list",
    ),
    path(
        "midterm-evaluations/<int:pk>/",
        MidTermEvaluationDetailView.as_view(),
        name="midterm-evaluation-detail",
    ),
]
