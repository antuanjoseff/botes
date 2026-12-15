import datetime
import math
import os
import gpxpy
from django.contrib.gis.geos import LineString, MultiLineString, Point
from django.core.management.base import BaseCommand
from kms.models import Botes, Kms, RouteGroup


class Command(BaseCommand):
    help = "Importa tots els arxius .gpx d'una carpeta com a rutes Kms i els agrupa dins d'un RouteGroup."

    def add_arguments(self, parser):
        parser.add_argument("folder", type=str, help="Ruta de la carpeta amb els fitxers .gpx")
        parser.add_argument(
            "--group",
            type=str,
            default=None,
            help="Nom del grup de rutes (per defecte el nom de la carpeta).",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Simula la importació sense desar res a la base de dades.",
        )

    def handle(self, *args, **options):
        folder = options["folder"]
        group_name = options["group"] or os.path.basename(os.path.normpath(folder))
        dry_run = options["dry_run"]

        if not os.path.isdir(folder):
            self.stderr.write(self.style.ERROR(f"No existeix la carpeta: {folder}"))
            return

        gpx_files = sorted(f for f in os.listdir(folder) if f.lower().endswith(".gpx"))
        if not gpx_files:
            self.stderr.write(self.style.ERROR(f"No s'han trobat fitxers .gpx a {folder}"))
            return

        self.stdout.write(f"Trobats {len(gpx_files)} fitxers .gpx a {folder} -> Grup: '{group_name}'")

        group = None
        if not dry_run:
            group, created = RouteGroup.objects.get_or_create(name=group_name)
            if created:
                self.stdout.write(f"Creat nou grup: '{group_name}'")

        default_bota = Botes.objects.order_by("-id").first()
        imported = 0

        for filename in gpx_files:
            filepath = os.path.join(folder, filename)
            try:
                with open(filepath, "r", encoding="utf-8") as f:
                    gpx = gpxpy.parse(f)
            except Exception as exc:
                self.stderr.write(f"[ERROR] {filename}: {exc}")
                continue

            all_segments = []
            all_elevations = []
            all_times = []
            total_dist_m = 0.0
            track_name = None

            for track in gpx.tracks:
                if not track_name and track.name:
                    track_name = track.name.strip()
                for segment in track.segments:
                    seg_pts = []
                    prev_pt = None
                    for pt in segment.points:
                        seg_pts.append((pt.longitude, pt.latitude))
                        all_elevations.append(pt.elevation)
                        all_times.append(pt.time)
                        if prev_pt is not None:
                            lon1, lat1 = math.radians(prev_pt.longitude), math.radians(prev_pt.latitude)
                            lon2, lat2 = math.radians(pt.longitude), math.radians(pt.latitude)
                            dlat = lat2 - lat1
                            dlon = lon2 - lon1
                            a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
                            total_dist_m += 6371000.0 * 2 * math.asin(min(1.0, math.sqrt(a)))
                        prev_pt = pt
                    if len(seg_pts) >= 2:
                        all_segments.append(LineString(seg_pts))

            if not all_segments:
                self.stderr.write(f"[OMÈS] {filename}: sense segments vàlids")
                continue

            ruta_name = track_name or os.path.splitext(filename)[0]
            dist_km = round(total_dist_m / 1000.0, 1)

            gpx_date = None
            if gpx.time:
                gpx_date = gpx.time.date()
            else:
                first_t = next((t for t in all_times if t is not None), None)
                if first_t:
                    gpx_date = first_t.date()
            if not gpx_date:
                gpx_date = datetime.date.today()

            self.stdout.write(f"[GPX] {filename} -> '{ruta_name}' ({dist_km} km, {gpx_date})")

            if not dry_run:
                if group.routes.filter(ruta=ruta_name, date=gpx_date).exists():
                    self.stdout.write(f"  -> Ja existeix al grup '{group_name}', omès.")
                    continue

                obj = Kms(
                    ruta=ruta_name,
                    date=gpx_date,
                    distancia=dist_km,
                    bota=default_bota,
                    geom=MultiLineString(all_segments),
                    elevations=all_elevations if any(e is not None for e in all_elevations) else None,
                    timestamps=all_times if any(t is not None for t in all_times) else None,
                )
                obj.compute_elevation_stats()
                obj.compute_duration()
                obj.save()
                group.routes.add(obj)
            imported += 1

        mode = "DRY-RUN" if dry_run else "IMPORTAT"
        self.stdout.write(self.style.SUCCESS(f"Finalitzat ({mode}): {imported} rutes processades per al grup '{group_name}'."))
