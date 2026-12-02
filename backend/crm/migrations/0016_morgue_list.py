import json
from pathlib import Path

from django.db import migrations


def load_morgues(apps, schema_editor):
    Place = apps.get_model("crm", "Place")
    path = Path(__file__).resolve().parent.parent / "data" / "morgues.json"
    rows = json.loads(path.read_text(encoding="utf-8"))
    for row in rows:
        name = str(row.get("name") or "").strip()
        address = str(row.get("address") or "").strip()
        if not name or not address:
            continue
        Place.objects.get_or_create(
            name=name,
            address=address,
            is_morgue=True,
            defaults={"is_test": False},
        )


class Migration(migrations.Migration):

    dependencies = [
        ("crm", "0015_checkout_payment_and_origin"),
    ]

    operations = [
        migrations.RunPython(load_morgues, migrations.RunPython.noop),
    ]
