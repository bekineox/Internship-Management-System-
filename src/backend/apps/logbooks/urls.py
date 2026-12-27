from django.urls import path

from .views import (
    AttendanceClassifyView,
    AttendanceDetailView,
    AttendanceListCreateView,
    LogEntryDetailView,
    LogEntryFeedbackCreateView,
    LogEntryListCreateView,
    SupervisorLogSummaryView,
)

logbook_urlpatterns = [
    path("log-entries/", LogEntryListCreateView.as_view(), name="log-entry-list"),
    path("log-entries/<int:pk>/", LogEntryDetailView.as_view(), name="log-entry-detail"),
    path(
        "log-entries/<int:pk>/feedback/",
        LogEntryFeedbackCreateView.as_view(),
        name="log-entry-feedback",
    ),
    path("attendance/", AttendanceListCreateView.as_view(), name="attendance-list"),
    path("attendance/<int:pk>/", AttendanceDetailView.as_view(), name="attendance-detail"),
    path(
        "attendance/<int:pk>/classify/",
        AttendanceClassifyView.as_view(),
        name="attendance-classify",
    ),
    path(
        "supervisor/log-summary/",
        SupervisorLogSummaryView.as_view(),
        name="supervisor-log-summary",
    ),
]
