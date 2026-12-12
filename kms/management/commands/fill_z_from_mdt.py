import os
import zipfile
from django.conf import settings
from django.contrib.gis.gdal import CoordTransform, GDALRaster, SpatialReference
from django.contrib.gis.geos import Point
from django.core.management.base import BaseCommand
from django.db.models import Q
from kms.models import Kms


class Command(BaseCommand):
    help = "Omple elevations, elevation_gain i elevation_profile des dels fitxers MDT 5x5m de la carpeta mdt/ per a rutes sense Z."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Només mostra què es modificaria sense desar canvis a la base de dades.",
        )

    def handle(self, *args, **options):
        dry_run = options["dry_run"]
        mdt_dir = os.path.join(settings.BASE_DIR, "mdt")

        if not os.path.isdir(mdt_dir):
            self.stderr.write(self.style.ERROR(f"No existeix el directori: {mdt_dir}"))
            return

        zip_files = sorted(f for f in os.listdir(mdt_dir) if f.lower().endswith(".zip"))
        if not zip_files:
            self.stderr.write(self.style.ERROR(f"No s'han trobat fitxers .zip a {mdt_dir}"))
            return

        self.stdout.write(f"Indexant {len(zip_files)} fitxers MDT a {mdt_dir}...")

        tiles = []
        for zf_name in zip_files:
            zf_path = os.path.join(mdt_dir, zf_name)
            try:
                with zipfile.ZipFile(zf_path, "r") as zf:
                    txt_names = [n for n in zf.namelist() if n.lower().endswith((".txt", ".asc"))]
                    if not txt_names:
                        continue
                    vsi_path = f"/vsizip/{zf_path}/{txt_names[0]}"
                    raster = GDALRaster(vsi_path, write=False)
                    tiles.append({
                        "name": zf_name,
                        "vsi_path": vsi_path,
                        "extent": raster.extent,  # (xmin, ymin, xmax, ymax)
                        "width": raster.width,
                        "height": raster.height,
                        "gt": raster.geotransform,
                        "nodata": raster.bands[0].nodata_value,
                        "data": None,
                    })
            except Exception as exc:
                self.stderr.write(f"[AVÍS] Error indexant {zf_name}: {exc}")

        self.stdout.write(f"Indexats {len(tiles)} fulls MDT.")

        qs = Kms.objects.filter(
            Q(elevations__isnull=True) | Q(elevations=[]),
            geom__isnull=False,
        )
        total_routes = qs.count()
        self.stdout.write(f"Rutes sense Z a processar: {total_routes}")

        ct = CoordTransform(SpatialReference(4326), SpatialReference(25831))
        updated = 0

        def sample_elevation(x, y):
            for tile in tiles:
                xmin, ymin, xmax, ymax = tile["extent"]
                if xmin <= x <= xmax and ymin <= y <= ymax:
                    if tile["data"] is None:
                        r = GDALRaster(tile["vsi_path"], write=False)
                        tile["data"] = r.bands[0].data()
                    gt = tile["gt"]
                    col = int((x - gt[0]) / gt[1])
                    row = int((y - gt[3]) / gt[5])
                    if 0 <= col < tile["width"] and 0 <= row < tile["height"]:
                        val = float(tile["data"][row, col])
                        if tile["nodata"] is not None and val == tile["nodata"]:
                            return None
                        return round(val, 2)
            return None

        for obj in qs.iterator():
            coords = []
            for line in obj.geom.coords:
                coords.extend(line)
            if not coords:
                continue

            elevs = []
            for lon, lat in coords:
                pt = Point(lon, lat, srid=4326)
                pt.transform(ct)
                elevs.append(sample_elevation(pt.x, pt.y))

            valid_count = sum(1 for e in elevs if e is not None)
            if valid_count < 2:
                self.stdout.write(
                    self.style.WARNING(
                        f"[FORA MDT] Kms id={obj.id} ({obj.ruta}) | {valid_count}/{len(coords)} punts dins MDT"
                    )
                )
                continue

            self.stdout.write(
                f"[MDT] Kms id={obj.id} ({obj.ruta}) | {valid_count}/{len(coords)} punts amb Z"
            )

            if not dry_run:
                obj.elevations = elevs
                obj.compute_elevation_stats()
                Kms.objects.filter(pk=obj.pk).update(
                    elevations=obj.elevations,
                    elevation_gain=obj.elevation_gain,
                    elevation_profile=obj.elevation_profile,
                )
            updated += 1

        mode = "DRY-RUN" if dry_run else "ACTUALITZAT"
        self.stdout.write(self.style.SUCCESS(f"Finalitzat ({mode}): {updated}/{total_routes} rutes actualitzades."))
