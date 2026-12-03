import json
from decimal import Decimal
from pathlib import Path

from django.db import migrations


def add_missing(product_model, rows, section, group, inscriptions):
    for row in rows:
        if product_model.objects.filter(sku=row["sku"]).exists():
            continue
        product_model.objects.create(
            section=section,
            group=group,
            sku=row["sku"],
            name=row["name"],
            image=row["image"],
            default_price=Decimal(row["price"]),
            options={"inscriptions": inscriptions} if row["sku"] == "ЛЗ" else {},
            is_hidden=False,
            is_test=False,
            unit="",
        )


def load_new_catalog_cards(apps, schema_editor):
    Product = apps.get_model("crm", "Product")
    Section = apps.get_model("crm", "CatalogSection")
    Group = apps.get_model("crm", "CatalogGroup")
    data = Path(__file__).resolve().parent.parent / "data"
    flowers = Section.objects.filter(name="Венки из живых цветов").first()
    if flowers is not None:
        group, _created = Group.objects.get_or_create(
            section=flowers,
            name="Венки из живых цветов",
            defaults={"sort_order": 2},
        )
        rows = json.loads((data / "live_flower_wreaths.json").read_text(encoding="utf-8"))
        add_missing(Product, rows, flowers, group, [])
    accessories = Section.objects.filter(name="Аксессуары и фоторамки").first()
    if accessories is None:
        return
    rows = json.loads((data / "grave_accessories.json").read_text(encoding="utf-8"))
    inscriptions = json.loads((data / "ribbon_inscriptions.json").read_text(encoding="utf-8"))
    add_missing(Product, rows, accessories, None, inscriptions)


class Migration(migrations.Migration):

    dependencies = [
        ("crm", "0056_live_flower_arrangements"),
    ]

    operations = [
        migrations.RunPython(load_new_catalog_cards, migrations.RunPython.noop),
    ]
