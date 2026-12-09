from io import BytesIO
from unittest.mock import Mock, patch

import gpxpy
from django.contrib import admin
from django.contrib.gis.geos import LineString, MultiLineString
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.test import RequestFactory, SimpleTestCase
from django.urls import resolve, reverse

from .admin import CustomGeoWidget
from .models import Kms


class DownloadGpxTests(SimpleTestCase):
    def setUp(self):
        self.model_admin = admin.site._registry[Kms]
        self.factory = RequestFactory()
        self.user = Mock(is_active=True, is_staff=True)
        self.user.has_perm.return_value = True
        self.route = Kms(
            id=42, ruta='Camí & riu', distancia=2, bota_id=None,
            geom=MultiLineString(
                LineString((2.1, 41.1), (2.2, 41.2)),
                LineString((2.3, 41.3), (2.4, 41.4)),
                srid=4326,
            ),
        )

    def download(self, method='get'):
        url = reverse('admin:kms_kms_download_gpx', args=[self.route.pk])
        request = getattr(self.factory, method)(url)
        request.user = self.user
        request._dont_enforce_csrf_checks = True
        match = resolve(url)
        with patch.object(self.model_admin, 'get_object', return_value=self.route):
            return match.func(request, *match.args, **match.kwargs)

    def test_original_file_is_downloaded_unchanged(self):
        original = (
            b'<?xml version="1.0" encoding="UTF-8"?>'
            b'<gpx version="1.1" creator="test" xmlns="http://www.topografix.com/GPX/1/1">'
            b'<trk><trkseg><trkpt lat="41.1" lon="2.1"><ele>123</ele>'
            b'<time>2026-01-02T03:04:05Z</time></trkpt></trkseg></trk></gpx>'
        )
        self.route.gpx_file = 'uploaded_gpx_files/original.gpx'
        with patch.object(self.route.gpx_file.storage, 'open', return_value=BytesIO(original)):
            response = self.download()
            self.assertEqual(b''.join(response.streaming_content), original)
            response.close()
        self.assertEqual(response['Content-Type'], 'application/gpx+xml')
        self.assertEqual(response['Content-Disposition'], 'attachment; filename="ruta-42.gpx"')
        point = gpxpy.parse(original).tracks[0].segments[0].points[0]
        self.assertEqual(point.elevation, 123)
        self.assertEqual(point.time.isoformat(), '2026-01-02T03:04:05+00:00')

    def test_geometry_fallback_preserves_segments_and_omits_missing_data(self):
        self.route.gpx_file = 'uploaded_gpx_files/missing.gpx'
        with patch.object(self.route.gpx_file.storage, 'open', side_effect=FileNotFoundError):
            response = self.download()
        gpx = gpxpy.parse(response.content)
        self.assertEqual(gpx.tracks[0].name, 'Camí & riu')
        segments = gpx.tracks[0].segments
        self.assertEqual(
            [[(p.longitude, p.latitude) for p in segment.points] for segment in segments],
            [[(2.1, 41.1), (2.2, 41.2)], [(2.3, 41.3), (2.4, 41.4)]],
        )
        for segment in segments:
            for point in segment.points:
                self.assertIsNone(point.elevation)
                self.assertIsNone(point.time)

    def test_missing_file_and_geometry_return_404(self):
        self.route.geom = None
        self.route.gpx_file = 'uploaded_gpx_files/missing.gpx'
        with patch.object(self.route.gpx_file.storage, 'open', side_effect=FileNotFoundError):
            with self.assertRaises(Http404):
                self.download()

    def test_geometry_without_original_file(self):
        response = self.download()
        self.assertEqual(len(gpxpy.parse(response.content).tracks[0].segments), 2)

    def test_storage_errors_other_than_missing_file_are_not_hidden(self):
        self.route.gpx_file = 'uploaded_gpx_files/original.gpx'
        with patch.object(self.route.gpx_file.storage, 'open', side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                self.download()

    def test_view_permission_is_required(self):
        self.user.has_perm.return_value = False
        with self.assertRaises(PermissionDenied):
            self.download()

    def test_only_get_is_allowed(self):
        self.assertEqual(self.download(method='post').status_code, 405)

    def test_download_link_and_empty_route(self):
        self.assertIn('/admin/kms/kms/42/gpx/', self.model_admin.descarregar_gpx(self.route))
        self.route.geom = None
        self.assertEqual(self.model_admin.descarregar_gpx(self.route), 'Sense traçat')


class RouteMapWidgetTests(SimpleTestCase):
    def test_legacy_widget_context_is_preserved(self):
        context = {'widget': {'attrs': {}}, 'geom_type': 'MultiLineString'}
        with patch(
            'django.contrib.gis.forms.widgets.BaseGeometryWidget.get_context',
            return_value=context,
        ):
            self.assertEqual(CustomGeoWidget().get_context('geom', None, {}), context)

    def test_admin_form_renders_map_with_geometry_and_options(self):
        request = RequestFactory().get('/')
        request.user = Mock(is_active=True, is_staff=True)
        request.user.has_perm.return_value = True
        route = Kms(
            id=42, ruta='Ruta', distancia=2, bota_id=None,
            geom=MultiLineString(LineString((2.1, 41.1), (2.2, 41.2)), srid=4326),
        )
        form = admin.site._registry[Kms].get_form(request, route)(instance=route)
        html = str(form['geom'])

        self.assertIn('id="id_geom_map"', html)
        self.assertIn('data-width="600" data-height="400"', html)
        self.assertIn('name="geom"', html)
        self.assertIn("geom_name: 'MultiLineString'", html)
        self.assertIn("map_id: 'id_geom_map'", html)
        self.assertIn('map_srid: 3857', html)
        self.assertIn('default_lat: 41.95', html)
        self.assertIn('default_lon: 3', html)
        self.assertIn('new MapWidget(options)', html)
        self.assertIn('MultiLineString', html)
