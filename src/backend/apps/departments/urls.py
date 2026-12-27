from django.urls import path

from .views import (
    DepartmentDetailView,
    DepartmentListCreateView,
    ProgramDetailView,
    ProgramListCreateView,
)

department_urlpatterns = [
    path("departments/", DepartmentListCreateView.as_view(), name="department-list-create"),
    path("departments/<int:pk>/", DepartmentDetailView.as_view(), name="department-detail"),
    path("programs/", ProgramListCreateView.as_view(), name="program-list-create"),
    path("programs/<int:pk>/", ProgramDetailView.as_view(), name="program-detail"),
]
