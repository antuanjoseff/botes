import datetime
import math
import os
import re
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
            "--parent",
            type=str,
            default=None,
            help="Nom del grup pare (opcional).",
        )
        parser.add_argument(
            "--numbered-subfolders",
            action="store_true",
            help="Importa les subcarpetes numerades (1..6) com a subgrups del grup --group.",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Simula la importació sense desar res a la base de dades.",
        )

    def handle(self, *args, **options):
        folder = options["folder"]
        group_name = options["group"] or os.path.basename(os.path.normpath(folder))
        parent_name = options["parent"]
        numbered_subfolders = options["numbered_subfolders"]
        dry_run = options["dry_run"]

        if not os.path.isdir(folder):
            self.stderr.write(self.style.ERROR(f"No existeix la carpeta: {folder}"))
            return

        if numbered_subfolders:
            subfolders = sorted(
                d for d in os.listdir(folder)
                if os.path.isdir(os.path.join(folder, d)) and re.match(r"^0?[1-6](\D|$)", d)
            )
            if not subfolders:
                self.stderr.write(self.style.ERROR(f"No s'han trobat subcarpetes numerades (1-6) a {folder}"))
                return

            self.stdout.write(f"Grup pare: '{group_name}' | Subcarpetes trobades: {subfolders}")
            parent_group = None
            if not dry_run:
                parent_group, _ = RouteGroup.objects.get_or_create(name=group_name)

            seen_routes = set()
            for sub in subfolders:
                sub_path = os.path.join(folder, sub)
                self._import_folder(
                    sub_path,
                    sub,
                    parent_group=parent_group,
                    dry_run=dry_run,
                    seen_routes=seen_routes,
                )
            return

        parent_group = None
        if parent_name and not dry_run:
            parent_group, _ = RouteGroup.objects.get_or_create(name=parent_name)

        self._import_folder(folder, group_name, parent_group=parent_group, dry_run=dry_run)

    def _import_folder(self, folder, group_name, parent_group=None, dry_run=False, seen_routes=None):
        gpx_files = sorted(
            (f for f in os.listdir(folder) if f.lower().endswith(".gpx")),
            key=lambda s: [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", s)],
        )
        if not gpx_files:
            self.stderr.write(self.style.WARNING(f"No s'han trobat fitxers .gpx a {folder}"))
            return

        self.stdout.write(f"Trobats {len(gpx_files)} fitxers .gpx a {folder} -> Grup: '{group_name}'")

        group = None
        if not dry_run:
            group, created = RouteGroup.objects.get_or_create(
                name=group_name,
                defaults={"parent": parent_group},
            )
            if not created and parent_group and group.parent_id != parent_group.pk:
                group.parent = parent_group
                group.save(update_fields=["parent"])
            if created:
                self.stdout.write(f"Creat nou grup: '{group_name}'")

        default_bota = Botes.objects.order_by("-id").first()
        imported = 0

        for filename in gpx_files:
            filepath = os.path.join(folder, filename)
            try:
                with open(filepath, "r", encoding="utf-8", errors="replace") as f:
                    raw_xml = f.read()
                try:
                    gpx = gpxpy.parse(raw_xml)
                except Exception:
                    # Fallback per a GPX amb prefixos XML no declarats dins <extensions>
                    cleaned = re.sub(r"<extensions>.*?</extensions>", "", raw_xml, flags=re.DOTALL)
                    cleaned = re.sub(r"</?[a-zA-Z0-9_-]+:([a-zA-Z0-9_-]+)", lambda m: m.group(0).split(":")[0][0:1] + m.group(1) if not m.group(0).startswith("</") else "</" + m.group(1), cleaned)
                    gpx = gpxpy.parse(cleaned)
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

            first_coord = all_segments[0].coords[0]
            last_coord = all_segments[-1].coords[-1]
            route_key = (
                round(first_coord[0], 3),
                round(first_coord[1], 3),
                round(last_coord[0], 3),
                round(last_coord[1], 3),
                dist_km,
            )
            if seen_routes is not None:
                if route_key in seen_routes:
                    self.stdout.write(f"[DUPLICAT] {filename} -> '{ruta_name}' ja importat en una carpeta anterior, omès.")
                    continue
                seen_routes.add(route_key)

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
