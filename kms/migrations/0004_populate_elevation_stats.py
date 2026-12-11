from django.db import migrations


def populate_elevation_stats(apps, schema_editor):
    Kms = apps.get_model("kms", "Kms")
    for obj in Kms.objects.filter(elevations__isnull=False).iterator():
        elevs = [e for e in (obj.elevations or []) if e is not None]
        if len(elevs) < 2 or max(elevs) - min(elevs) < 0.1:
            continue

        gain = sum(max(0, elevs[i] - elevs[i - 1]) for i in range(1, len(elevs)))
        obj.elevation_gain = round(gain)

        max_pts = 28
        if len(elevs) <= max_pts:
            obj.elevation_profile = [round(e, 1) for e in elevs]
        else:
            step = (len(elevs) - 1) / (max_pts - 1)
            obj.elevation_profile = [round(elevs[round(i * step)], 1) for i in range(max_pts)]

        obj.save(update_fields=["elevation_gain", "elevation_profile"])


def reverse_populate(apps, schema_editor):
    Kms = apps.get_model("kms", "Kms")
    Kms.objects.update(elevation_gain=None, elevation_profile=None)


class Migration(migrations.Migration):

    dependencies = [
        ("kms", "0003_kms_elevation_gain_kms_elevation_profile"),
    ]

    operations = [
        migrations.RunPython(populate_elevation_stats, reverse_populate),
    ]
