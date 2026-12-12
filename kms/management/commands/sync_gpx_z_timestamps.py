import os
import gpxpy
from django.conf import settings
from django.core.management.base import BaseCommand
from kms.models import Kms


class Command(BaseCommand):
    help = "Omple elevations, timestamps, desnivell, perfil i durada des de uploaded_gpx_files/ si coincideixen data i punts."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Només mostra què es modificaria sense desar canvis a la base de dades.",
        )
        parser.add_argument(
            "--check-dates",
            action="store_true",
            help="Només imprimeix les coincidències per data entre els GPX i la base de dades.",
        )

    def handle(self, *args, **options):
        dry_run = options["dry_run"]
        check_dates = options["check_dates"]
        gpx_dir = os.path.join(settings.BASE_DIR, "uploaded_gpx_files")

        if not os.path.isdir(gpx_dir):
            self.stderr.write(self.style.ERROR(f"No existeix el directori: {gpx_dir}"))
            return

        gpx_files = sorted(f for f in os.listdir(gpx_dir) if f.lower().endswith(".gpx"))
        self.stdout.write(f"Trobats {len(gpx_files)} fitxers GPX a {gpx_dir}")

        updated = 0
        skipped = 0

        for filename in gpx_files:
            filepath = os.path.join(gpx_dir, filename)
            try:
                with open(filepath, "r", encoding="utf-8") as f:
                    gpx = gpxpy.parse(f)
            except Exception as exc:
                self.stderr.write(f"[ERROR] {filename}: {exc}")
                continue

            pts = []
            for track in gpx.tracks:
                for segment in track.segments:
                    for pt in segment.points:
                        pts.append(pt)

            if not pts:
                continue

            gpx_date = None
            if gpx.time:
                gpx_date = gpx.time.date()
            else:
                first_t = next((p.time for p in pts if p.time is not None), None)
                if first_t:
                    gpx_date = first_t.date()

            if not gpx_date:
                skipped += 1
                continue

            candidates = Kms.objects.filter(date=gpx_date)
            for obj in candidates:
                db_coords = []
                if obj.geom:
                    for line in obj.geom.coords:
                        db_coords.extend(line)

                if check_dates:
                    self.stdout.write(
                        f"{gpx_date} ({len(pts)} pts) | {obj.date} ({len(db_coords)} pts) | "
                        f"Z={bool(obj.elevations)} T={bool(obj.timestamps)}"
                    )
                    updated += 1
                    continue

                needs_elev = not obj.elevations
                needs_ts = not obj.timestamps
                if not needs_elev and not needs_ts:
                    continue

                if not obj.geom:
                    continue

                if len(db_coords) != len(pts):
                    continue

                # Comprovar que el primer i l'últim punt coincideixen (tolerància ~100m)
                tol = 0.001
                first_match = (
                    abs(db_coords[0][0] - pts[0].longitude) < tol
                    and abs(db_coords[0][1] - pts[0].latitude) < tol
                )
                last_match = (
                    abs(db_coords[-1][0] - pts[-1].longitude) < tol
                    and abs(db_coords[-1][1] - pts[-1].latitude) < tol
                )
                if not (first_match and last_match):
                    continue

                new_elevs = [p.elevation for p in pts]
                new_times = [p.time for p in pts]
                has_elev = any(e is not None for e in new_elevs)
                has_time = any(t is not None for t in new_times)

                if not has_elev and not has_time:
                    continue

                self.stdout.write(
                    f"[MATCH] {filename} ({gpx_date}) -> Kms id={obj.id} ({obj.ruta}) "
                    f"| punts={len(pts)} | Z={has_elev} | T={has_time}"
                )

                if not dry_run:
                    if needs_elev and has_elev:
                        obj.elevations = new_elevs
                        obj.compute_elevation_stats()
                    if needs_ts and has_time:
                        obj.timestamps = new_times
                        obj.compute_duration()
                    Kms.objects.filter(pk=obj.pk).update(
                        elevations=obj.elevations,
                        timestamps=obj.timestamps,
                        elevation_gain=obj.elevation_gain,
                        elevation_profile=obj.elevation_profile,
                        duration=obj.duration,
                    )
                updated += 1

        mode = "DRY-RUN" if dry_run else "ACTUALITZAT"
        self.stdout.write(self.style.SUCCESS(f"Finalitzat ({mode}): {updated} rutes processades, {skipped} GPX sense data."))
