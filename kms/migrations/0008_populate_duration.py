from django.db import migrations


def populate_duration(apps, schema_editor):
    Kms = apps.get_model("kms", "Kms")
    qs = Kms.objects.filter(timestamps__isnull=False).exclude(timestamps=[])
    for obj in qs.iterator():
        first_ts = next((t for t in obj.timestamps if t is not None), None)
        last_ts = next((t for t in reversed(obj.timestamps) if t is not None), None)
        if not first_ts or not last_ts:
            continue
        total_seconds = int((last_ts - first_ts).total_seconds())
        if total_seconds <= 0:
            continue
        hours, remainder = divmod(total_seconds, 3600)
        minutes, seconds = divmod(remainder, 60)
        obj.duration = f"{hours:02d}:{minutes:02d}:{seconds:02d}"
        obj.save(update_fields=["duration"])


class Migration(migrations.Migration):

    dependencies = [
        ("kms", "0007_kms_duration"),
    ]

    operations = [
        migrations.RunPython(populate_duration, migrations.RunPython.noop),
    ]
