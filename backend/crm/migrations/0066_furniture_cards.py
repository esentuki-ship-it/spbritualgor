from decimal import Decimal

from django.db import migrations


CARDS = [
    {
        "sku": "Р-003",
        "name": "Закрутка на гроб",
        "price": "300.00",
        "image": "/catalog/furnitura/zakrutka.jpg",
    },
    {
        "sku": "РЗ-002",
        "name": "Защелка для гроба металлическая",
        "price": "300.00",
        "image": "/catalog/furnitura/zaschelka.jpg",
    },
    {
        "sku": "РС",
        "name": "Ручка на гроб «Скоба»",
        "price": "600.00",
        "image": "/catalog/furnitura/ruchka-skoba.jpg",
    },
    {
        "sku": "РЛ",
        "name": "Ручка на гроб «Лилия»",
        "price": "600.00",
        "image": "/catalog/furnitura/ruchka-liliya.jpg",
    },
    {
        "sku": "КГ-001",
        "name": "Крест на гроб «Стандарт»",
        "price": "800.00",
        "image": "/catalog/furnitura/krest-standart.jpg",
    },
    {
        "sku": "",
        "name": "Ручка на гроб «Металл»",
        "price": "1000.00",
        "image": "/catalog/furnitura/ruchka-metall.jpg",
    },
    {
        "sku": "КГ-005",
        "name": "Крест на гроб «Польский»",
        "price": "1000.00",
        "image": "/catalog/furnitura/krest-polskiy.jpg",
    },
    {
        "sku": "РГ-02",
        "name": "Распятие на гроб",
        "price": "1000.00",
        "image": "/catalog/furnitura/raspyatie.jpg",
    },
    {
        "sku": "КГ-002/1",
        "name": "Крест на гроб «Ажурный №2»",
        "price": "1200.00",
        "image": "/catalog/furnitura/krest-azhurnyy-2.jpg",
    },
]


def load_furniture(apps, schema_editor):
    Product = apps.get_model("crm", "Product")
    Section = apps.get_model("crm", "CatalogSection")
    section, _created = Section.objects.get_or_create(name="Фурнитура", defaults={"sort_order": 9})
    for row in CARDS:
        lookup = {"section": section, "name": row["name"]}
        if row["sku"]:
            lookup = {"sku": row["sku"]}
        product = Product.objects.filter(**lookup).first()
        fields = {
            "section": section,
            "group": None,
            "sku": row["sku"],
            "name": row["name"],
            "unit": "шт.",
            "image": row["image"],
            "default_price": Decimal(row["price"]),
            "options": {},
            "is_hidden": False,
            "is_test": False,
        }
        if product is None:
            Product.objects.create(**fields)
        else:
            for key, value in fields.items():
                setattr(product, key, value)
            product.save()


def remove_furniture(apps, schema_editor):
    Product = apps.get_model("crm", "Product")
    names = [row["name"] for row in CARDS]
    Product.objects.filter(section__name="Фурнитура", name__in=names).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("crm", "0065_load_cemetery_list"),
    ]

    operations = [
        migrations.RunPython(load_furniture, remove_furniture),
    ]
