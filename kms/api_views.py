from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import AllowAny
from rest_framework.pagination import PageNumberPagination
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework.filters import OrderingFilter
from django.db import models

from .models import Kms
from .serializers import KmsSerializer, KmsGeoJSONSerializer
from .filters import KmsFilterSet
from .utils import build_gpx_response  # <-- Afegeix aquest import


class KmsPagination(PageNumberPagination):
    """Paginación personalizada para rutas."""

    page_size = 50
    page_size_query_param = "page_size"
    max_page_size = 100


class KmsViewSet(viewsets.ReadOnlyModelViewSet):
    """API para listar y recuperar rutas KMS."""

    queryset = (
        Kms.objects.filter(geom__isnull=False)
        .exclude(geom__isempty=True)
        .order_by("-date")
    )
    serializer_class = KmsSerializer  # Por defecto, sin geometria
    permission_classes = [AllowAny]
    pagination_class = KmsPagination

    filter_backends = [DjangoFilterBackend, OrderingFilter]
    filterset_class = KmsFilterSet
    ordering_fields = ["date", "distancia", "ruta", "elevation_gain"]
    ordering = ["-date"]

    def get_serializer_class(self):
        """Usar KmsGeoJSONSerializer solo para detalle (retrieve)."""
        if self.action == "retrieve":
            return KmsGeoJSONSerializer
        return KmsSerializer

    @action(detail=True, methods=["get"])
    def geojson(self, request, pk=None):
        """Endpoint específico para obtener una ruta en formato GeoJSON."""
        ruta = self.get_object()
        serializer = KmsGeoJSONSerializer(ruta)
        return Response(serializer.data)

    @action(detail=True, methods=["get"])
    def gpx(self, request, pk=None):
        """Endpoint específico para exportar una ruta en formato GPX."""
        ruta = self.get_object()
        return build_gpx_response(ruta)

    @action(detail=False, methods=["get"])
    def geojson_all(self, request):
        """Endpoint para obtener TODAS las rutas en formato GeoJSON (FeatureCollection)."""
        queryset = self.filter_queryset(self.get_queryset())

        features = []
        for ruta in queryset:
            serializer = self.get_serializer(ruta)
            features.append(serializer.data["geojson"])

        return Response({"type": "FeatureCollection", "features": features})

    @action(detail=False, methods=["get"])
    def stats(self, request):
        """Estadísticas de las rutas (total km, número de rutas, etc.)."""
        queryset = self.filter_queryset(self.get_queryset())

        return Response(
            {
                "total_routes": queryset.count(),
                "total_distance_km": sum(ruta.distancia for ruta in queryset),
                "average_distance_km": queryset.values("distancia").aggregate(
                    avg=models.Avg("distancia")
                )["avg"]
                or 0,
            }
        )
