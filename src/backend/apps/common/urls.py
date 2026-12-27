from django.urls import path

from .views import health, health_ready

urlpatterns = [
    path("health/", health, name="health"),
    path("health/ready/", health_ready, name="health-ready"),
]
