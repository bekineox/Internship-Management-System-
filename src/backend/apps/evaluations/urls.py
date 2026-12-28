from django.urls import path

from .views import (
    EvaluationCriterionDetailView,
    EvaluationCriterionListCreateView,
    MidTermEvaluationDetailView,
    MidTermEvaluationListCreateView,
    SupervisorEvaluationDetailView,
    SupervisorEvaluationListCreateView,
    SupervisorEvaluationSubmitView,
)

evaluation_urlpatterns = [
    path(
        "evaluation-criteria/",
        EvaluationCriterionListCreateView.as_view(),
        name="evaluation-criterion-list",
    ),
    path(
        "evaluation-criteria/<int:pk>/",
        EvaluationCriterionDetailView.as_view(),
        name="evaluation-criterion-detail",
    ),
    path(
        "supervisor-evaluations/",
        SupervisorEvaluationListCreateView.as_view(),
        name="supervisor-evaluation-list",
    ),
    path(
        "supervisor-evaluations/<int:pk>/",
        SupervisorEvaluationDetailView.as_view(),
        name="supervisor-evaluation-detail",
    ),
    path(
        "supervisor-evaluations/<int:pk>/submit/",
        SupervisorEvaluationSubmitView.as_view(),
        name="supervisor-evaluation-submit",
    ),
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
