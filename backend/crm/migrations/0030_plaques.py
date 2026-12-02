import json
from decimal import Decimal
from pathlib import Path

from django.db import migrations


def load_plaques(apps, schema_editor):
    Product = apps.get_model("crm", "Product")
    Section = apps.get_model("crm", "CatalogSection")
    section = Section.objects.filter(name="Аксессуары и фоторамки").first()
    if section is None:
        return
    path = Path(__file__).resolve().parent.parent / "data" / "plaques.json"
    rows = json.loads(path.read_text(encoding="utf-8"))
    for row in rows:
        sku = row["sku"]
        product = Product.objects.filter(sku=sku).first() if sku else None
        if product is None and not sku:
            product = Product.objects.filter(section=section, sku="", name=row["name"]).first()
        if product is None:
            Product.objects.create(
                section=section,
                group=None,
                sku=sku,
                name=row["name"],
                image=row["image"],
                default_price=Decimal(row["price"]),
                options={},
                is_hidden=False,
                is_test=False,
                unit="",
            )
            continue
        product.section = section
        product.group = None
        product.name = row["name"]
        product.image = row["image"]
        product.default_price = Decimal(row["price"])
        product.is_hidden = False
        product.is_test = False
        if sku:
            product.sku = sku
        product.save()


class Migration(migrations.Migration):

    dependencies = [
        ("crm", "0029_urns_with_photos"),
    ]

    operations = [
        migrations.RunPython(load_plaques, migrations.RunPython.noop),
    ]
