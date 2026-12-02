from decimal import Decimal

from django.db import migrations


def replace_pine_coffin(apps, schema_editor):
    Product = apps.get_model("crm", "Product")
    Section = apps.get_model("crm", "CatalogSection")
    Group = apps.get_model("crm", "CatalogGroup")
    section = Section.objects.filter(name="Гробы").first()
    group = None
    if section is not None:
        group = Group.objects.filter(section=section, name="Гробы обитые тканью").order_by("id").first()
    product = Product.objects.filter(name="Гроб сосновый").order_by("id").first()
    if product is None and group is not None:
        product = Product.objects.filter(group=group, sku="").order_by("id").first()
    taken = Product.objects.filter(sku="ГБ-15").order_by("id").first()
    if taken is not None and (product is None or taken.pk != product.pk):
        product = taken
    fields = {
        "section": section or getattr(product, "section", None),
        "group": group or getattr(product, "group", None),
        "sku": "ГБ-15",
        "name": 'Заготовка "Мусульманская" не обитая',
        "image": "/catalog/groby-obitye-tkanyu/gb-15.jpg",
        "default_price": Decimal("9200.00"),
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
        ("crm", "0047_messenger_channels"),
    ]

    operations = [
        migrations.RunPython(replace_pine_coffin, migrations.RunPython.noop),
    ]
