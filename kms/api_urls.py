from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .api_views import KmsViewSet

# Crear router para registrar el viewset
router = DefaultRouter()
router.register(r'kms', KmsViewSet, basename='kms')

# URLs de la API
urlpatterns = [
    path('', include(router.urls)),
]
