from django.urls import path

from .views import CompanyDetailView, CompanyListCreateView

company_urlpatterns = [
    path("companies/", CompanyListCreateView.as_view(), name="company-list-create"),
    path("companies/<int:pk>/", CompanyDetailView.as_view(), name="company-detail"),
]
