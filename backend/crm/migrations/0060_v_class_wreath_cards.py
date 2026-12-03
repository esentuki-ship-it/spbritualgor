from decimal import Decimal

from django.db import migrations


HEIGHTS = [
    {"name": "130 см", "price": "13000.00"},
    {"name": "90 см", "price": "10000.00"},
]

CARDS = [
    {
        "name": "Венок «Президентский Ель»",
        "image": "/catalog/venki/v-class-prezidentskiy-el.jpg",
        "default_price": "13000.00",
        "options": {"heights": HEIGHTS},
    },
    {
        "name": "Венок «Андреевский Ель»",
        "image": "/catalog/venki/v-class-andreevskiy-el.jpg",
        "default_price": "13000.00",
        "options": {"heights": HEIGHTS},
    },
    {
        "name": "Венок «ВИ 20»",
        "image": "/catalog/venki/v-class-vi-20.jpg",
        "default_price": "13000.00",
        "options": {"heights": HEIGHTS},
    },
    {
        "name": "Венок «Цезарь»",
        "image": "/catalog/venki/v-class-tsezar.jpg",
        "default_price": "13000.00",
        "options": {"heights": HEIGHTS},
    },
    {
        "name": "Венок «Сердце Ель классическое» 70 см",
        "image": "/catalog/venki/v-class-serdtse-el.jpg",
        "default_price": "8500.00",
        "options": {},
    },
    {
        "name": "Флоретка «София» 75 см",
        "image": "/catalog/venki/v-class-floretka-sofiya.jpg",
        "default_price": "5500.00",
        "options": {},
    },
    {
        "name": "Венок «Евро Ель мини» 50 см",
        "image": "/catalog/venki/v-class-evro-el-mini.jpg",
        "default_price": "3500.00",
        "options": {},
    },
    {
        "name": "Корзина «София» большая",
        "image": "/catalog/venki/v-class-korzina-sofiya-bolshaya.jpg",
        "default_price": "9000.00",
        "options": {},
    },
]


def add_v_class_wreath_cards(apps, schema_editor):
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
    for row in CARDS:
        product = Product.objects.filter(section=section, group=group, name=row["name"]).first()
        fields = {
            "section": section,
            "group": group,
            "sku": "",
            "name": row["name"],
            "image": row["image"],
            "default_price": Decimal(row["default_price"]),
            "options": row["options"],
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
        ("crm", "0059_order_ready_marks"),
    ]

    operations = [
        migrations.RunPython(add_v_class_wreath_cards, migrations.RunPython.noop),
    ]
