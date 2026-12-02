from decimal import Decimal

from django.db import migrations


def add_v_class_skoba_el_wreath(apps, schema_editor):
    Product = apps.get_model("crm", "Product")
    Section = apps.get_model("crm", "CatalogSection")
    Group = apps.get_model("crm", "CatalogGroup")
    section = Section.objects.filter(name="Венки ритуальные").first()
    if section is None:
        return
    group, _created = Group.objects.get_or_create(
        section=section,
        name="V-класс",
        defaults={"sort_order": 3},
    )
    name = 'Венок «Скоба Ель» 90 × 130 см'
    product = Product.objects.filter(section=section, group=group, name=name).first()
    fields = {
        "section": section,
        "group": group,
        "sku": "",
        "name": name,
        "image": "/catalog/venki/v-class-skoba-el-90x130.jpg",
        "default_price": Decimal("13000.00"),
        "options": {},
        "is_hidden": False,
        "is_test": False,
        "unit": "",
    }
    if product is None:
        Product.objects.create(**fields)
        return
    for field, value in fields.items():
        setattr(product, field, value)
    product.save()


class Migration(migrations.Migration):

    dependencies = [
        ("crm", "0052_v_class_wreath_group"),
    ]

    operations = [
        migrations.RunPython(add_v_class_skoba_el_wreath, migrations.RunPython.noop),
    ]
