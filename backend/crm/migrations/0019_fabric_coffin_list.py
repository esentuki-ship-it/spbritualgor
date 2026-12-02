import json
from decimal import Decimal
from pathlib import Path

from django.db import migrations


def load_fabric_coffins(apps, schema_editor):
    Product = apps.get_model("crm", "Product")
    Section = apps.get_model("crm", "CatalogSection")
    Group = apps.get_model("crm", "CatalogGroup")
    section = Section.objects.filter(name="Гробы").first()
    if section is None:
        return
    group = Group.objects.filter(section=section, name="Гробы обитые тканью").order_by("id").first()
    if group is None:
        return
    path = Path(__file__).resolve().parent.parent / "data" / "fabric_coffins.json"
    rows = json.loads(path.read_text(encoding="utf-8"))
    for row in rows:
        sku = row["sku"]
        product = Product.objects.filter(sku__iexact=sku).order_by("id").first()
        if product is None and sku == "ГШ-01":
            product = Product.objects.filter(group=group, name='"Гладь" шелк').order_by("id").first()
        if product is None:
            Product.objects.create(
                section=section,
                group=group,
                sku=sku,
                name=row["name"],
                image=row["image"],
                default_price=Decimal(row["price"]),
                options={},
                is_test=False,
                unit="",
            )
            continue
        product.section = section
        product.group = group
        product.sku = sku
        product.name = row["name"]
        product.image = row["image"]
        product.default_price = Decimal(row["price"])
        product.is_test = False
        product.save()


class Migration(migrations.Migration):

    dependencies = [
        ("crm", "0018_glad_silk_coffin"),
    ]

    operations = [
        migrations.RunPython(load_fabric_coffins, migrations.RunPython.noop),
    ]
