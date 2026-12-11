import math
import gpxpy
from django.db import migrations
from django.db.models import Q


def populate_from_gpx_files(apps, schema_editor):
    Kms = apps.get_model("kms", "Kms")
    qs = Kms.objects.filter(
        Q(elevations__isnull=True) | Q(elevations=[]),
        gpx_file__isnull=False,
    ).exclude(gpx_file="")

    for obj in qs.iterator():
        try:
            with obj.gpx_file.storage.open(obj.gpx_file.name, "rb") as f:
                gpx = gpxpy.parse(f)
        except Exception:
            continue

        all_elevations = []
        all_times = []
        for track in gpx.tracks:
            for segment in track.segments:
                for pt in segment.points:
                    all_elevations.append(pt.elevation)
                    all_times.append(pt.time)

        if not all_elevations:
            continue

        obj.elevations = all_elevations
        obj.timestamps = all_times

        # Calcular elevation_gain i elevation_profile amb la lògica de TrackStatsCalculator
        coords = []
        if obj.geom:
            for line in obj.geom.coords:
                coords.extend(line)

        valid_elevs = []
        valid_dists = []
        total_dist = 0.0
        prev_pt = None

        for idx, elev in enumerate(all_elevations):
            pt = coords[idx] if idx < len(coords) else None
            if pt is not None and prev_pt is not None:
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

        if len(valid_elevs) >= 2 and max(valid_elevs) - min(valid_elevs) >= 0.1:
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

            gain = 0.0
            last_valid = smoothed[0]
            for val in smoothed[1:]:
                diff = val - last_valid
                if abs(diff) >= 4.0:
                    if diff > 0:
                        gain += diff
                    last_valid = val

            obj.elevation_gain = round(gain)

            max_pts = 28
            if n <= max_pts:
                obj.elevation_profile = [round(e, 1) for e in valid_elevs]
            else:
                step = (n - 1) / (max_pts - 1)
                obj.elevation_profile = [round(valid_elevs[round(i * step)], 1) for i in range(max_pts)]

        obj.save(update_fields=["elevations", "timestamps", "elevation_gain", "elevation_profile"])


class Migration(migrations.Migration):

    dependencies = [
        ("kms", "0005_recalculate_elevation_gain"),
    ]

    operations = [
        migrations.RunPython(populate_from_gpx_files, migrations.RunPython.noop),
    ]
