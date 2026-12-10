# kms/utils.py
import logging
import gpxpy.gpx
from django.http import FileResponse, Http404, HttpResponse

logger = logging.getLogger(__name__)


def build_gpx_response(obj):
    filename = f"ruta-{obj.pk}.gpx"

    if obj.gpx_file:
        try:
            original = obj.gpx_file.storage.open(obj.gpx_file.name, "rb")
            return FileResponse(
                original,
                as_attachment=True,
                filename=filename,
                content_type="application/gpx+xml",
            )
        except FileNotFoundError:
            logger.warning("No s'ha trobat el GPX original de la ruta %s.", obj.pk)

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
