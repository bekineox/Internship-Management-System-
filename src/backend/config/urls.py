"""Root URL configuration.

API routes live under /api/. Django admin is mounted at /django-admin/ so it can
never collide with a frontend route named /admin. In production the compiled React
SPA is served by WhiteNoise (static assets) and a catch-all view (client routes).
"""

from django.conf import settings
from django.contrib import admin
from django.urls import include, path, re_path
from drf_spectacular.views import SpectacularAPIView, SpectacularRedocView, SpectacularSwaggerView

from apps.accounts.urls import auth_urlpatterns, user_urlpatterns
from apps.applications.urls import application_urlpatterns
from apps.common.views import spa_index
from apps.companies.urls import company_urlpatterns
from apps.defenses.urls import defense_urlpatterns
from apps.departments.urls import department_urlpatterns
from apps.documents.urls import document_urlpatterns
from apps.evaluations.urls import evaluation_urlpatterns
from apps.grading.urls import grading_urlpatterns
from apps.logbooks.urls import logbook_urlpatterns
from apps.notifications.urls import notification_urlpatterns
from apps.opportunities.urls import position_urlpatterns
from apps.placements.urls import placement_urlpatterns
from apps.reports.urls import report_urlpatterns
from apps.students.urls import student_urlpatterns

urlpatterns = [
    path("django-admin/", admin.site.urls),
    path("api/", include("apps.common.urls")),
    path("api/auth/", include(auth_urlpatterns)),
    path("api/", include(user_urlpatterns)),
    path("api/", include(department_urlpatterns)),
    path("api/", include(company_urlpatterns)),
    path("api/", include(notification_urlpatterns)),
    path("api/", include(position_urlpatterns)),
    path("api/", include(student_urlpatterns)),
    path("api/", include(application_urlpatterns)),
    path("api/", include(placement_urlpatterns)),
    path("api/", include(document_urlpatterns)),
    path("api/", include(logbook_urlpatterns)),
    path("api/", include(evaluation_urlpatterns)),
    path("api/", include(report_urlpatterns)),
    path("api/", include(defense_urlpatterns)),
    path("api/", include(grading_urlpatterns)),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("api/redoc/", SpectacularRedocView.as_view(url_name="schema"), name="redoc"),
]

if settings.SERVE_FRONTEND_SPA:
    urlpatterns += [
        re_path(r"^(?!api/|django-admin/|static/).*$", spa_index, name="spa-index"),
    ]
