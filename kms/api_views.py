from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import AllowAny
from rest_framework.pagination import PageNumberPagination
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework.filters import OrderingFilter
from django.db import models

from .models import Kms, RouteGroup
from .serializers import (
    KmsSerializer,
    KmsGeoJSONSerializer,
    RouteGroupSerializer,
    RouteGroupDetailSerializer,
)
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


class RouteGroupViewSet(viewsets.ModelViewSet):
    """API CRUD per a grups de rutes, amb accions per afegir/eliminar rutes."""

    queryset = RouteGroup.objects.prefetch_related("routes").all()
    permission_classes = [AllowAny]

    def get_serializer_class(self):
        if self.action == "retrieve":
            return RouteGroupDetailSerializer
        return RouteGroupSerializer

    @action(detail=True, methods=["post"])
    def add_route(self, request, pk=None):
        group = self.get_object()
        route_id = request.data.get("route_id")
        if not route_id:
            return Response({"detail": "Cal indicar route_id."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            route = Kms.objects.get(pk=route_id)
        except Kms.DoesNotExist:
            return Response({"detail": "Ruta no trobada."}, status=status.HTTP_404_NOT_FOUND)
        group.routes.add(route)
        return Response(RouteGroupSerializer(group).data)

    @action(detail=True, methods=["post"])
    def remove_route(self, request, pk=None):
        group = self.get_object()
        route_id = request.data.get("route_id")
        if not route_id:
            return Response({"detail": "Cal indicar route_id."}, status=status.HTTP_400_BAD_REQUEST)
        group.routes.remove(route_id)
        return Response(RouteGroupSerializer(group).data)
