from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.http import FileResponse
import os

def serve_frontend(request):
    index_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'botes/templates/kms/dist/index.html')
    if os.path.exists(index_path):
        return FileResponse(open(index_path, 'rb'), content_type='text/html')
    raise FileNotFoundError("Frontend not found")

urlpatterns = [
    path('botes/admin/', admin.site.urls),
    path('botes/', include('kms.urls')),
    path('botes/api/', include('kms.api_urls')),
    path('botes/map/', serve_frontend),
] + static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)

# Servir assets del frontend
frontend_dist = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'botes/templates/kms/dist')
if os.path.exists(frontend_dist):
    urlpatterns += static('/botes/map/assets/', document_root=os.path.join(frontend_dist, 'assets'))




