from django.contrib import admin
from django.urls import path
from django.views.generic import RedirectView
from django.conf import settings
from django.conf.urls.static import static

urlpatterns = [
    path('admin/', admin.site.urls),  # imprescindible
    path('botes/', RedirectView.as_view(url='/admin/', permanent=True)),  # ruta absoluta
] + static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
