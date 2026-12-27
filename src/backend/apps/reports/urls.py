from django.urls import path

from .views import (
    FinalReportAcknowledgeLateView,
    FinalReportDetailView,
    FinalReportListView,
    PlacementFinalReportUploadView,
    PlacementReportDeadlineView,
)

report_urlpatterns = [
    path(
        "placements/<int:pk>/report-deadline/",
        PlacementReportDeadlineView.as_view(),
        name="placement-report-deadline",
    ),
    path(
        "placements/<int:pk>/final-report/",
        PlacementFinalReportUploadView.as_view(),
        name="placement-final-report-upload",
    ),
    path(
        "final-reports/",
        FinalReportListView.as_view(),
        name="final-report-list",
    ),
    path(
        "final-reports/<int:pk>/",
        FinalReportDetailView.as_view(),
        name="final-report-detail",
    ),
    path(
        "final-reports/<int:pk>/acknowledge-late/",
        FinalReportAcknowledgeLateView.as_view(),
        name="final-report-acknowledge-late",
    ),
]
