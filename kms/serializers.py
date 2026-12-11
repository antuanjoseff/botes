from rest_framework import serializers
from .models import Kms
from django.contrib.gis.geos import GEOSGeometry
import json


class KmsSerializer(serializers.ModelSerializer):
    """Serializer básico para rutas KMS."""

    class Meta:
        model = Kms
        fields = ['id', 'ruta', 'date', 'distancia', 'botes', 'comentari', 'elevation_profile', 'elevation_gain', 'duration']


class KmsGeoJSONSerializer(serializers.ModelSerializer):
    """Serializer con soporte GeoJSON para MapLibre."""
    
    geojson = serializers.SerializerMethodField()
    
    class Meta:
        model = Kms
        fields = ['id', 'ruta', 'date', 'distancia', 'botes', 'comentari', 'geojson', 'elevations', 'timestamps']
    
    def get_geojson(self, obj):
        """Convierte la geometría MultiLineString a GeoJSON."""
        if not obj.geom:
            return None
        
        geom_json = json.loads(obj.geom.geojson)
        
        return {
            "type": "Feature",
            "geometry": geom_json,
            "properties": {
                "id": obj.id,
                "name": obj.ruta,
                "distance": obj.distancia,
                "date": obj.date.isoformat() if obj.date else None,
                "boots": obj.botes,
                "comment": obj.comentari,
            }
        }
