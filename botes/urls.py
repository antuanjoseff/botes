from django.contrib import admin
from django.urls import path, re_path, include
from django.conf import settings
from django.views.static import serve
from django.http import FileResponse, Http404
import os


def serve_frontend(request):
    index_path = os.path.join(settings.BASE_DIR, "botes/templates/kms/dist/index.html")
    if os.path.exists(index_path):
        return FileResponse(open(index_path, "rb"), content_type="text/html")
    raise Http404("Frontend not found")


frontend_dist = os.path.join(settings.BASE_DIR, "botes/templates/kms/dist")

urlpatterns = [
    path("botes/admin/", admin.site.urls),
    re_path(r"^botes/map/?$", serve_frontend),
    re_path(
        r"^botes/map/assets/(?P<path>.*)$",
        serve,
        {"document_root": os.path.join(frontend_dist, "assets")},
    ),
    path("botes/", include("kms.urls")),
    path("botes/api/", include("kms.api_urls")),
    re_path(r"^static/(?P<path>.*)$", serve, {"document_root": settings.STATIC_ROOT}),
]
