from decimal import Decimal

from django.db import migrations


def show_batiste_set(apps, schema_editor):
    Product = apps.get_model("crm", "Product")
    Section = apps.get_model("crm", "CatalogSection")
    Group = apps.get_model("crm", "CatalogGroup")
    section = Section.objects.filter(name="Текстиль в гроб").first()
    if section is None:
        return
    group, _created = Group.objects.get_or_create(
        section=section,
        name="Комплекты",
        defaults={"sort_order": 1},
    )
    product = Product.objects.filter(sku="ПР-005").first()
    if product is None:
        product = Product.objects.filter(name='Набор для погребения "Батист" с вышивкой и атласной лентой').first()
    fields = {
        "section": section,
        "group": group,
        "sku": "ПР-005",
        "name": 'Набор для погребения "Батист" с вышивкой и атласной лентой',
        "image": "/catalog/tekstil-v-grob/pr-005.jpg",
        "default_price": Decimal("8500.00"),
        "options": {},
        "is_hidden": False,
        "is_test": False,
        "unit": "",
    }
    if product is None:
        Product.objects.create(**fields)
        return
    for name, value in fields.items():
        setattr(product, name, value)
    product.save()


class Migration(migrations.Migration):

    dependencies = [
        ("crm", "0044_lacquered_standard_coffins"),
    ]

    operations = [
        migrations.RunPython(show_batiste_set, migrations.RunPython.noop),
    ]
