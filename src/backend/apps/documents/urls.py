from django.urls import path

from .views import DocumentDownloadView

document_urlpatterns = [
    path(
        "documents/<int:pk>/download/",
        DocumentDownloadView.as_view(),
        name="document-download",
    ),
]
