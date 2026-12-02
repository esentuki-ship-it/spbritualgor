import json
from decimal import Decimal
from pathlib import Path

from django.db import migrations


def load_textile_sets(apps, schema_editor):
    Product = apps.get_model("crm", "Product")
    Section = apps.get_model("crm", "CatalogSection")
    section = Section.objects.filter(name="Текстиль в гроб").first()
    if section is None:
        return
    path = Path(__file__).resolve().parent.parent / "data" / "textile_sets.json"
    rows = json.loads(path.read_text(encoding="utf-8"))
    for row in rows:
        sku = row["sku"]
        product = Product.objects.filter(sku=sku).first()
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
        product.save()


class Migration(migrations.Migration):

    dependencies = [
        ("crm", "0021_traur_options"),
    ]

    operations = [
        migrations.RunPython(load_textile_sets, migrations.RunPython.noop),
    ]
