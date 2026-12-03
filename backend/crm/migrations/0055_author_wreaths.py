import json
from decimal import Decimal
from pathlib import Path

from django.db import migrations


def load_author_wreaths(apps, schema_editor):
    Product = apps.get_model("crm", "Product")
    Section = apps.get_model("crm", "CatalogSection")
    Group = apps.get_model("crm", "CatalogGroup")
    section = Section.objects.filter(name="Венки ритуальные").first()
    if section is None:
        return
    group, _created = Group.objects.get_or_create(
        section=section,
        name="Авторские венки",
        defaults={"sort_order": 4},
    )
    path = Path(__file__).resolve().parent.parent / "data" / "author_wreaths.json"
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
        ("crm", "0054_show_catalog_products_with_photos"),
    ]

    operations = [
        migrations.RunPython(load_author_wreaths, migrations.RunPython.noop),
    ]
