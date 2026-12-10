from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
import os

urlpatterns = [
    path('admin/', admin.site.urls),
    path('botes/', include('kms.urls')),
    path('botes/api/', include('kms.api_urls')),
] + static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)

# Servir el frontend Vue
frontend_dist = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'botes/templates/kms/dist')
if os.path.exists(frontend_dist):
    # Servir index.html per a /botes/map
    from django.views.generic import TemplateView
    urlpatterns.insert(0, path('botes/map/', TemplateView.as_view(template_name='kms/dist/index.html')))
    # Servir assets
    urlpatterns += static('/botes/map/assets/', document_root=os.path.join(frontend_dist, 'assets'))


