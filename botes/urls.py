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
    path("admin/", admin.site.urls),
    re_path(r"^$", serve_frontend),
    re_path(
        r"^assets/(?P<path>.*)$",
        serve,
        {"document_root": os.path.join(frontend_dist, "assets")},
    ),
    re_path(
        r"^glyphs/(?P<path>.*)$",
        serve,
        {"document_root": os.path.join(frontend_dist, "glyphs")},
    ),
    re_path(
        r"^glyphs/(?P<path>.*)$",
        serve,
        {"document_root": os.path.join(frontend_dist, "glyphs")},
    ),
    path("api/", include("kms.api_urls")),
    path("", include("kms.urls")),
    re_path(r"^static/(?P<path>.*)$", serve, {"document_root": settings.STATIC_ROOT}),
]
