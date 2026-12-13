from django.contrib import admin
from django.urls import path, include
from fuel.views import health, map_page
urlpatterns = [
    path("admin/", admin.site.urls),
    path("health/", health),
    path("api/v1/", include("fuel.urls")),
    path("", map_page),
]
