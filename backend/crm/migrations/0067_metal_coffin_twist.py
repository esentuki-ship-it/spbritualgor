from decimal import Decimal

from django.db import migrations


def load_metal_twist(apps, schema_editor):
    Product = apps.get_model("crm", "Product")
    Section = apps.get_model("crm", "CatalogSection")
    section, _created = Section.objects.get_or_create(name="Фурнитура", defaults={"sort_order": 9})
    fields = {
        "section": section,
        "group": None,
        "sku": "Р-005",
        "name": "Закрутка на гроб метал",
        "unit": "шт.",
        "image": "",
        "default_price": Decimal("500.00"),
        "options": {},
        "is_hidden": False,
        "is_test": False,
    }
    product = Product.objects.filter(sku="Р-005").first()
    if product is None:
        Product.objects.create(**fields)
        return
    for key, value in fields.items():
        setattr(product, key, value)
    product.save()


def remove_metal_twist(apps, schema_editor):
    Product = apps.get_model("crm", "Product")
    Product.objects.filter(sku="Р-005", name="Закрутка на гроб метал").delete()


class Migration(migrations.Migration):
    dependencies = [
        ("crm", "0066_furniture_cards"),
    ]

    operations = [
        migrations.RunPython(load_metal_twist, remove_metal_twist),
    ]
