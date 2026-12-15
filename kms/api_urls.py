from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .api_views import KmsViewSet, RouteGroupViewSet

# Crear router para registrar el viewset
router = DefaultRouter()
router.register(r'kms', KmsViewSet, basename='kms')
router.register(r'groups', RouteGroupViewSet, basename='groups')

# URLs de la API
urlpatterns = [
    path('', include(router.urls)),
]
