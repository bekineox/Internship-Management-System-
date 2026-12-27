from django.urls import path

from .views import StudentDetailView, StudentEligibilityView, StudentListView

student_urlpatterns = [
    path("students/", StudentListView.as_view(), name="student-list"),
    path("students/<int:pk>/", StudentDetailView.as_view(), name="student-detail"),
    path(
        "students/<int:pk>/eligibility/",
        StudentEligibilityView.as_view(),
        name="student-eligibility",
    ),
]
