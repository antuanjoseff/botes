import django_filters
from .models import Kms
from django.contrib.gis.geos import Polygon, Point
from django.contrib.gis.db.models import Q


class KmsFilterSet(django_filters.FilterSet):
    """Filtros avanzados para rutas KMS."""
    
    date_from = django_filters.DateFilter(
        field_name='date',
        lookup_expr='gte',
        label='Fecha desde'
    )
    
    date_to = django_filters.DateFilter(
        field_name='date',
        lookup_expr='lte',
        label='Fecha hasta'
    )
    
    distance_min = django_filters.NumberFilter(
        field_name='distancia',
        lookup_expr='gte',
        label='Distancia mínima (km)'
    )
    
    distance_max = django_filters.NumberFilter(
        field_name='distancia',
        lookup_expr='lte',
        label='Distancia máxima (km)'
    )
    
    ruta = django_filters.CharFilter(
        field_name='ruta',
        lookup_expr='icontains',
        label='Nombre de la ruta'
    )
    
    botes = django_filters.CharFilter(
        field_name='botes',
        lookup_expr='icontains',
        label='Tipo de bota'
    )
    
    # Para búsqueda por bounding box (zona geográfica)
    bbox = django_filters.CharFilter(
        method='filter_bbox',
        label='Bounding box (min_lon,min_lat,max_lon,max_lat)'
    )
    
    class Meta:
        model = Kms
        fields = ['date_from', 'date_to', 'distance_min', 'distance_max', 'ruta', 'botes']
    
    def filter_bbox(self, queryset, name, value):
        """Filtra rutas que intersecan con todos los bounding boxes indicados (separados por ';')."""
        if not value:
            return queryset

        try:
            for part in value.split(';'):
                part = part.strip()
                if not part:
                    continue
                coords = [float(x) for x in part.split(',')]
                if len(coords) != 4:
                    continue

                min_lon, min_lat, max_lon, max_lat = coords
                bbox = Polygon((
                    (min_lon, min_lat),
                    (max_lon, min_lat),
                    (max_lon, max_lat),
                    (min_lon, max_lat),
                    (min_lon, min_lat),
                ))
                queryset = queryset.filter(geom__intersects=bbox)

            return queryset
        except (ValueError, TypeError):
            return queryset
