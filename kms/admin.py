from django.contrib import admin
from .models import Kms, Botes, GPXPoint, GPXTrack, gpxFile
from django.db.models import Sum, Max
from django.db.models import Subquery
from django.contrib.gis import admin as gisadmin
from django.contrib.gis.forms.widgets import OSMWidget
from django.contrib.gis.forms.widgets import OpenLayersWidget
from django.contrib.gis.forms.widgets import BaseGeometryWidget
from django.core.exceptions import PermissionDenied
from django.http import FileResponse, Http404, HttpResponse
from django.urls import path, reverse
from django.utils.html import format_html
from django.utils.decorators import method_decorator
from django.views.decorators.http import require_GET
import gpxpy.gpx
import logging
import re
import xml.etree.ElementTree as ET

logger = logging.getLogger(__name__)


class CustomBotesFilter(admin.SimpleListFilter):
    title = "Per bota"
    parameter_name = "kms_kms"

    def lookups(self, request, model_admin):
        qs = Botes.objects.annotate(
            total=Sum("kms__distancia"), last_date=Max("kms__date")
        ).order_by("-last_date", "total")

        return [(item.id, f"{item.bota} ({int(item.total or 0)}kms)") for item in qs]

    def queryset(self, request, queryset):
        if self.value() is None:
            return queryset
        return queryset.filter(bota__exact=self.value())


class BotesAdmin(admin.ModelAdmin):
    model = Botes
    list_display = ("bota", "date", "last_date", "total")
    ordering = ("-date",)

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        qs = Botes.objects.annotate(
            total=Sum("kms__distancia"), last_date=Max("kms__date")
        )
        return qs

    def total(self, obj):
        return obj.total

    def last_date(self, obj):
        return obj.last_date

    total.short_description = "TOTAL (kms)"
    last_date.short_description = "ÚLTIMA RUTA"

    total.admin_order_field = "total"
    last_date.admin_order_field = "last_date"


class CustomGeoWidget(BaseGeometryWidget):
    template_name = "gis/custom_layers.html"
    map_srid = 3857
    default_lon = 3
    default_lat = 41.95
    default_zoom = 10

    class Media:
        css = {
            "all": (
                "https://cdn.jsdelivr.net/npm/ol@v7.2.2/ol.css",
                "gis/css/ol3.css",
            )
        }
        js = (
            "https://cdn.jsdelivr.net/npm/ol@v7.2.2/dist/ol.js",
            "gis/js/OLMapWidget_custom.js",
        )

    def serialize(self, value):
        return value.json if value else ""

    def deserialize(self, value):
        geom = super().deserialize(value)
        # GeoJSON assumes WGS84 (4326). Use the map's SRID instead.
        # if geom and json_regex.match(value) and self.map_srid != 4326:
        if geom and self.map_srid != 4326:
            geom.srid = self.map_srid
        return geom

    def get_context(self, name, value, attrs):
        context = super().get_context(name, value, attrs)
        if "geom_type" not in context:
            widget = context["widget"]
            widget_attrs = widget["attrs"]
            context.update(
                id=widget_attrs.get("id", f"id_{name}"),
                name=widget["name"],
                geom_type=widget_attrs["geom_name"],
                map_srid=widget_attrs["map_srid"],
                display_raw=widget_attrs["display_raw"],
                default_zoom=widget_attrs["default_zoom"],
                default_lat=widget_attrs["default_lat"],
                default_lon=widget_attrs["default_lon"],
            )
        return context

    def __init__(self, attrs=None):
        super().__init__()
        for key in ("default_lon", "default_lat", "default_zoom"):
            self.attrs[key] = getattr(self, key)

        if attrs:
            self.attrs.update(attrs)


class KmsAdmin(gisadmin.GISModelAdmin):
    list_filter = (CustomBotesFilter,)
    gis_widget = CustomGeoWidget
    ordering = ("-date", "distancia", "ruta")
    list_display = ("ruta", "date", "distancia", "descarregar_gpx", "descarregar_kml")

    class Meta:
        widgets = {"geom": CustomGeoWidget}

    def get_readonly_fields(self, request, obj=None):
        return ["descarregar_gpx", "descarregar_kml"] if obj else []

    def get_urls(self):
        return [
            path(
                "<path:object_id>/gpx/",
                self.admin_site.admin_view(self.download_gpx),
                name="kms_kms_download_gpx",
            ),
            path(
                "<path:object_id>/kml/",
                self.admin_site.admin_view(self.download_kml),
                name="kms_kms_download_kml",
            ),
        ] + super().get_urls()

    @admin.display(description="GPX")
    def descarregar_gpx(self, obj):
        if not obj.gpx_file and not obj.geom:
            return "Sense traçat"
        url = reverse(
            "admin:kms_kms_download_gpx",
            args=[obj.pk],
            current_app=self.admin_site.name,
        )
        return format_html('<a href="{}">Descarregar GPX</a>', url)

    @admin.display(description="KML")
    def descarregar_kml(self, obj):
        if not obj.gpx_file and not obj.geom:
            return "Sense traçat"
        url = reverse(
            "admin:kms_kms_download_kml",
            args=[obj.pk],
            current_app=self.admin_site.name,
        )
        return format_html('<a href="{}">Descarregar KML</a>', url)

    @method_decorator(require_GET)
    def download_gpx(self, request, object_id):
        obj = self.get_object(request, object_id)
        if obj is None:
            raise Http404("No s'ha trobat la ruta.")
        if not self.has_view_or_change_permission(request, obj):
            raise PermissionDenied

        filename = f"ruta-{obj.pk}.gpx"
        if obj.gpx_file:
            try:
                original = obj.gpx_file.storage.open(obj.gpx_file.name, "rb")
            except FileNotFoundError:
                logger.warning("No s'ha trobat el GPX original de la ruta %s.", obj.pk)
            else:
                return FileResponse(
                    original,
                    as_attachment=True,
                    filename=filename,
                    content_type="application/gpx+xml",
                )

        if not obj.geom or obj.geom.empty:
            raise Http404("Aquesta ruta no té cap fitxer GPX ni geometria disponible.")

        gpx = gpxpy.gpx.GPX()
        track = gpxpy.gpx.GPXTrack(name=obj.ruta)
        gpx.tracks.append(track)

        point_index = 0
        for line in obj.geom:
            segment = gpxpy.gpx.GPXTrackSegment()
            track.segments.append(segment)
            for coords in line.coords:
                elevation = coords[2] if len(coords) > 2 else None
                timestamp = None

                if obj.timestamps and point_index < len(obj.timestamps):
                    timestamp = obj.timestamps[point_index]

                if obj.elevations and point_index < len(obj.elevations):
                    elevation = obj.elevations[point_index]

                segment.points.append(
                    gpxpy.gpx.GPXTrackPoint(
                        latitude=coords[1],
                        longitude=coords[0],
                        elevation=elevation,
                        time=timestamp,
                    )
                )
                point_index += 1

        response = HttpResponse(
            gpx.to_xml(version="1.1"), content_type="application/gpx+xml"
        )
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response

    @method_decorator(require_GET)
    def download_kml(self, request, object_id):
        obj = self.get_object(request, object_id)
        if obj is None:
            raise Http404("No s'ha trobat la ruta.")
        if not self.has_view_or_change_permission(request, obj):
            raise PermissionDenied

        if not obj.geom or obj.geom.empty:
            raise Http404("Aquesta ruta no té cap geometria disponible.")

        filename = f"ruta-{obj.pk}.kml"

        ET.register_namespace("", "http://www.opengis.net/kml/2.2")

        kml = ET.Element("kml", xmlns="http://www.opengis.net/kml/2.2")
        document = ET.SubElement(kml, "Document")
        name = ET.SubElement(document, "name")
        name.text = obj.ruta

        for idx, line in enumerate(obj.geom):
            placemark = ET.SubElement(document, "Placemark")
            name_pm = ET.SubElement(placemark, "name")
            name_pm.text = f"{obj.ruta} - Segment {idx + 1}"

            linestring = ET.SubElement(placemark, "LineString")
            coordinates = ET.SubElement(linestring, "coordinates")

            coords_list = []
            for coords in line.coords:
                if len(coords) > 2:
                    coords_list.append(f"{coords[0]},{coords[1]},{coords[2]}")
                else:
                    coords_list.append(f"{coords[0]},{coords[1]},0")

            coordinates.text = "\n".join(coords_list)

        tree = ET.ElementTree(kml)
        kml_content = ET.tostring(kml, encoding="unicode")
        kml_content = '<?xml version="1.0" encoding="UTF-8"?>\n' + kml_content

        response = HttpResponse(
            kml_content, content_type="application/vnd.google-earth.kml+xml"
        )
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response

    def get_ordering(self, request):
        return ["-date"]

    # elevations i timestamps s'emplenen automàticament en pujar el GPX
    exclude = ("botes", "elevations", "timestamps")


admin.site.register(Botes, BotesAdmin)
admin.site.register(Kms, KmsAdmin)


from .models import RouteGroup


@admin.register(RouteGroup)
class RouteGroupAdmin(admin.ModelAdmin):
    list_display = ("name", "parent", "created_at")
    search_fields = ("name",)
    filter_horizontal = ("routes",)
