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
import gpxpy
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
