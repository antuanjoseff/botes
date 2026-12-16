 # from django.db import models
from django.contrib.auth.models import User
import datetime
from django.db.models import Sum

from django.contrib.gis.db import models
from django.contrib import admin
from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver
from django.contrib.postgres.fields import ArrayField
from django.contrib.gis.geos import Point, LineString, MultiLineString
import math
import gpxpy
import math
import gpxpy.gpx
from django.contrib.gis.geos import GEOSGeometry, WKTWriter

# from django.conf import settings

def GPX_Folder(instance, filename):
    return "uploaded_gpx_files/%s" % (filename)

class gpxFile(models.Model):
    title = models.CharField("Title", max_length=100)
    gpx_file = models.FileField(upload_to=GPX_Folder, blank=True)

    def __unicode__(self):
        return self.title

class GPXPoint(models.Model):
    name = models.CharField("Name", max_length=50, blank=True)
    description = models.CharField("Description", max_length=250, blank=True)
    gpx_file = models.ForeignKey(gpxFile, on_delete=models.CASCADE)
    point = models.PointField()
    objects = models.Manager()

    def __unicode__(self):
        return unicode(self.name)

class GPXTrack(models.Model):
    track = models.MultiLineStringField(dim=4)
    gpx_file = models.ForeignKey(gpxFile, on_delete=models.CASCADE)
    objects = models.Manager()

class Botes(models.Model):
    id = models.AutoField(primary_key=True)
    bota = models.CharField(max_length=50, null=False, blank=False)
    date = models.DateField(default=None, null=True, verbose_name='Data compra')

    def __str__(self):
        u"""bota."""
        return "%s" % (self.bota)

class Kms(models.Model):
    """Llistat d'excursions."""

    def get_default_botes():
        return Botes.objects.all().order_by('-id')[:1]

    BOTES = [
        ('Salomon negres (no gorotex)', 'Salomon negres (no gorotex)'),
        ('Salomon vermelles', 'Salomon vermelles'),
        ('Salomon verdes', 'Salomon verdes'),
        ('Salewa', 'Salewa'),
        ('Salomon no cordills', 'Salomon no cordills'),
    ]

    id = models.AutoField(primary_key=True)

    date = models.DateField(default=datetime.date.today)
    ruta = models.TextField(default='',max_length=255, null=False, blank=False)
    distancia = models.FloatField(null=False, blank=False, verbose_name="Distancia (kms)")
    botes = models.CharField(choices=BOTES, max_length=50,
                             default='Salomon negres (no gorotex)', null=False, blank=False)
    bota = models.ForeignKey(Botes, null=True, default=get_default_botes, on_delete=models.CASCADE)
    comentari = models.CharField(default='', null=True, blank=True, max_length=255)

    gpx_file = models.FileField(upload_to=GPX_Folder, default=None, null=True, blank=True)
    geom = models.MultiLineStringField(default=None, null=True, dim=2, blank=True)
    # Alçada i instant de cada node del track. NULL per a les rutes antigues.
    elevations = ArrayField(models.FloatField(null=True), default=None, null=True, blank=True,
                            verbose_name="Alçades (m)")
    timestamps = ArrayField(models.DateTimeField(null=True), default=None, null=True, blank=True,
                            verbose_name="Marques de temps")
    elevation_gain = models.IntegerField(default=None, null=True, blank=True,
                                         verbose_name="Desnivell positiu (m)")
    elevation_profile = ArrayField(models.FloatField(), default=None, null=True, blank=True,
                                   verbose_name="Perfil d'elevació simplificat")
    duration = models.CharField(max_length=16, default=None, null=True, blank=True,
                                verbose_name="Durada (hh:mm:ss)")

    def compute_duration(self):
        """Calcula i assigna la durada en format hh:mm:ss a partir de self.timestamps."""
        if not self.timestamps:
            self.duration = None
            return
        first_ts = next((t for t in self.timestamps if t is not None), None)
        last_ts = next((t for t in reversed(self.timestamps) if t is not None), None)
        if not first_ts or not last_ts:
            self.duration = None
            return
        total_seconds = int((last_ts - first_ts).total_seconds())
        if total_seconds <= 0:
            self.duration = None
            return
        hours, remainder = divmod(total_seconds, 3600)
        minutes, seconds = divmod(remainder, 60)
        self.duration = f"{hours:02d}:{minutes:02d}:{seconds:02d}"

    def compute_elevation_stats(self):
        """Calcula i assigna elevation_gain i elevation_profile amb la lògica de TrackStatsCalculator."""
        raw_elevs = self.elevations or []
        if not raw_elevs:
            self.elevation_gain = None
            self.elevation_profile = None
            return

        # 1. Recollir punts amb elevació vàlida i distància acumulada (en metres)
        coords = []
        if self.geom:
            for line in self.geom.coords:
                coords.extend(line)

        valid_elevs = []
        valid_dists = []
        total_dist = 0.0
        prev_pt = None

        for idx, elev in enumerate(raw_elevs):
            pt = coords[idx] if idx < len(coords) else None
            if pt is not None and prev_pt is not None:
                # Haversine en metres (pt = (lon, lat))
                lon1, lat1 = math.radians(prev_pt[0]), math.radians(prev_pt[1])
                lon2, lat2 = math.radians(pt[0]), math.radians(pt[1])
                dlat = lat2 - lat1
                dlon = lon2 - lon1
                a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
                total_dist += 6371000.0 * 2 * math.asin(min(1.0, math.sqrt(a)))
            if pt is not None:
                prev_pt = pt

            if elev is not None:
                valid_elevs.append(float(elev))
                valid_dists.append(total_dist)

        if len(valid_elevs) < 2 or max(valid_elevs) - min(valid_elevs) < 0.1:
            self.elevation_gain = None
            self.elevation_profile = None
            return

        # 2. Suavitzat amb finestra de ±40 m (o ±7 punts si no hi ha distàncies)
        smoothed = []
        n = len(valid_elevs)
        if valid_dists[-1] > 0:
            half_window = 40.0
            left = 0
            right = 0
            window_sum = 0.0
            for i in range(n):
                d = valid_dists[i]
                while right < n and valid_dists[right] <= d + half_window:
                    window_sum += valid_elevs[right]
                    right += 1
                while left < n and valid_dists[left] < d - half_window:
                    window_sum -= valid_elevs[left]
                    left += 1
                count = right - left
                smoothed.append(window_sum / count if count > 0 else valid_elevs[i])
        else:
            half_pts = 7
            for i in range(n):
                lo = max(0, i - half_pts)
                hi = min(n, i + half_pts + 1)
                smoothed.append(sum(valid_elevs[lo:hi]) / (hi - lo))

        # 3. Càlcul de pujada amb llindar de 4.0 m (histèresi)
        threshold = 4.0
        gain = 0.0
        last_valid = smoothed[0]
        for val in smoothed[1:]:
            diff = val - last_valid
            if abs(diff) >= threshold:
                if diff > 0:
                    gain += diff
                last_valid = val

        self.elevation_gain = round(gain)

        # 4. Perfil simplificat per al sidebar (màxim 28 punts)
        max_pts = 28
        if n <= max_pts:
            self.elevation_profile = [round(e, 1) for e in valid_elevs]
        else:
            step = (n - 1) / (max_pts - 1)
            self.elevation_profile = [round(valid_elevs[round(i * step)], 1) for i in range(max_pts)]

    def save(self, *args, **kwargs):
        # Solo limpiamos si se va a procesar un nuevo archivo GPX
        is_new_gpx_upload = bool(self.gpx_file and self.gpx_file.name)
        
        if is_new_gpx_upload:
            self.geom = None
            self.elevations = None
            self.timestamps = None

        # 1. Guardem primer perquè Django processi el fitxer pujat i el desi al disc
        super(Kms, self).save(*args, **kwargs)

        # 2. Comprovem si s'ha pujat un fitxer GPX nou
        if is_new_gpx_upload:
            # Utilitzem 'self.gpx_file.path' que obté automàticament la ruta correcta de producció a Docker
            with open(self.gpx_file.path, 'r', encoding='utf-8') as f:
                gpx = gpxpy.parse(f)

                if gpx.tracks:
                    all_segments = []
                    all_elevations = []
                    all_times = []
                    for track in gpx.tracks:
                        for segment in track.segments:
                            track_list_of_points = []
                            ar_elevations = []
                            ar_times = []
                            for point in segment.points:
                                point_in_segment = Point(point.longitude, point.latitude)
                                track_list_of_points.append(point_in_segment.coords)
                                ar_elevations.append(point.elevation)
                                ar_times.append(point.time)
                            new_track_segment = LineString(track_list_of_points)
                            all_segments.append(new_track_segment)
                            all_elevations.extend(ar_elevations)
                            all_times.extend(ar_times)

                    if all_segments:
                        self.geom = MultiLineString(all_segments)
                        self.elevations = all_elevations
                        self.timestamps = all_times
                        self.compute_elevation_stats()
                        self.compute_duration()

                # 3. Tornem a guardar ara que ja hem calculat i assignat la geometria (self.geom)
                super(Kms, self).save(*args, **kwargs)


    def __str__(self):
        u"""Llista una ruta."""
        return "%s (%s)" % (self.ruta, self.date)

    def colored_is_long(self):
        if self.distancia >= 30:
            cell_html = '<span style="color: red;">%s</span>'
        else:
            cell_html = '<span>%s</span>'
        # for below line, you may consider using 'format_html', instead of python's string formatting
        return cell_html % self.distancia

    colored_is_long.allow_tags = True


class RouteGroup(models.Model):
    """Grup de rutes (ex: etapes del GR-11) per visualitzar-les en bloc. Suporta subgrups."""

    name = models.CharField(max_length=150, unique=True, verbose_name="Nom del grup")
    description = models.TextField(default="", blank=True, verbose_name="Descripció")
    parent = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        related_name="subgroups",
        on_delete=models.SET_NULL,
        verbose_name="Grup pare",
    )
    routes = models.ManyToManyField(Kms, related_name="groups", blank=True, verbose_name="Rutes")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "Grup de rutes"
        verbose_name_plural = "Grups de rutes"

    def get_all_routes(self, _visited=None):
        """Retorna totes les rutes del grup i de tots els seus subgrups (sense duplicats)."""
        if _visited is None:
            _visited = set()
        if self.pk in _visited:
            return []
        _visited.add(self.pk)

        seen_ids = set()
        result = []
        for r in self.routes.all().order_by("date", "id"):
            if r.pk not in seen_ids:
                seen_ids.add(r.pk)
                result.append(r)
        for sub in self.subgroups.all().order_by("name"):
            for r in sub.get_all_routes(_visited):
                if r.pk not in seen_ids:
                    seen_ids.add(r.pk)
                    result.append(r)
        return result

    def __str__(self):
        return self.name
