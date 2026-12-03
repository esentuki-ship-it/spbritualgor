import json
from decimal import Decimal
from pathlib import Path

from django.db import migrations


def load_live_flower_arrangements(apps, schema_editor):
    Product = apps.get_model("crm", "Product")
    Section = apps.get_model("crm", "CatalogSection")
    Group = apps.get_model("crm", "CatalogGroup")
    section = Section.objects.filter(name="Венки из живых цветов").first()
    if section is None:
        return
    group, _created = Group.objects.get_or_create(
        section=section,
        name="Композиции из живых цветов",
        defaults={"sort_order": 1},
    )
    path = Path(__file__).resolve().parent.parent / "data" / "live_flower_arrangements.json"
    rows = json.loads(path.read_text(encoding="utf-8"))
    for row in rows:
        product = Product.objects.filter(sku=row["sku"]).first()
        fields = {
            "section": section,
            "group": group,
            "sku": row["sku"],
            "name": row["name"],
            "image": row["image"],
            "default_price": Decimal(row["price"]),
            "options": {},
            "is_hidden": False,
            "is_test": False,
            "unit": "",
        }
        if product is None:
            Product.objects.create(**fields)
            continue
        for field, value in fields.items():
            setattr(product, field, value)
        product.save()


class Migration(migrations.Migration):

    dependencies = [
        ("crm", "0055_author_wreaths"),
    ]

    operations = [
        migrations.RunPython(load_live_flower_arrangements, migrations.RunPython.noop),
    ]
