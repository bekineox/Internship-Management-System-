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
from apps.common.views import spa_index

urlpatterns = [
    path("django-admin/", admin.site.urls),
    path("api/", include("apps.common.urls")),
    path("api/auth/", include(auth_urlpatterns)),
    path("api/", include(user_urlpatterns)),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("api/redoc/", SpectacularRedocView.as_view(url_name="schema"), name="redoc"),
]

if settings.SERVE_FRONTEND_SPA:
    urlpatterns += [
        re_path(r"^(?!api/|django-admin/|static/).*$", spa_index, name="spa-index"),
    ]
