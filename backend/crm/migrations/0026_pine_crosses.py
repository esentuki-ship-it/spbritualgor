import json
from decimal import Decimal
from pathlib import Path

from django.db import migrations


def load_pine_crosses(apps, schema_editor):
    Product = apps.get_model("crm", "Product")
    Section = apps.get_model("crm", "CatalogSection")
    Group = apps.get_model("crm", "CatalogGroup")
    section = Section.objects.filter(name="Кресты на могилу").first()
    if section is None:
        return
    group, _created = Group.objects.get_or_create(
        section=section,
        name="Сосновые кресты",
        defaults={"sort_order": 1},
    )
    path = Path(__file__).resolve().parent.parent / "data" / "pine_crosses.json"
    rows = json.loads(path.read_text(encoding="utf-8"))
    for row in rows:
        sku = row["sku"]
        product = Product.objects.filter(sku=sku).first()
        if product is None:
            Product.objects.create(
                section=section,
                group=group,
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
        product.group = group
        product.name = row["name"]
        product.image = row["image"]
        product.default_price = Decimal(row["price"])
        product.is_hidden = False
        product.is_test = False
        product.save()


class Migration(migrations.Migration):

    dependencies = [
        ("crm", "0025_clothing_with_photos"),
    ]

    operations = [
        migrations.RunPython(load_pine_crosses, migrations.RunPython.noop),
    ]
