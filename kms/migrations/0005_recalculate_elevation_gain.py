import math
from django.db import migrations


def recalculate_elevation_gain(apps, schema_editor):
    Kms = apps.get_model("kms", "Kms")
    for obj in Kms.objects.filter(elevations__isnull=False).iterator():
        raw_elevs = obj.elevations or []
        if not raw_elevs:
            continue

        coords = []
        if obj.geom:
            for line in obj.geom.coords:
                coords.extend(line)

        valid_elevs = []
        valid_dists = []
        total_dist = 0.0
        prev_pt = None

        for idx, elev in enumerate(raw_elevs):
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

        if len(valid_elevs) < 2 or max(valid_elevs) - min(valid_elevs) < 0.1:
            continue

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
        obj.save(update_fields=["elevation_gain"])


class Migration(migrations.Migration):

    dependencies = [
        ("kms", "0004_populate_elevation_stats"),
    ]

    operations = [
        migrations.RunPython(recalculate_elevation_gain, migrations.RunPython.noop),
    ]
