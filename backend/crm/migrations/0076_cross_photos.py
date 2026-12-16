from decimal import Decimal

from django.db import migrations


CARDS = [
    {
        "sku": "КДЛ-120",
        "name": "Крест на могилу лиственница прямой (Темный, Иисус, 220 см)",
        "name_part": "лиственница прямой",
        "group": "Кресты из лиственницы",
        "sort_order": 6,
        "image": "/catalog/kresty-listvennitsa/kdl-120.jpg",
        "price": "29500.00",
        "options": {
            "colors": ["Темный, Иисус", "Темный, Богородица"],
            "heights": [{"name": "220 см", "price": "29500.00"}],
        },
    },
    {
        "sku": "КДЯ-04",
        "name": 'Крест на могилу из массива ясеня "Армянский" (Темный, 250 см)',
        "name_part": "Армянский",
        "group": "Кресты из ясеня",
        "sort_order": 7,
        "image": "/catalog/kresty-yasen/kdy-04.jpg",
        "price": "35000.00",
        "options": {
            "colors": ["Темный"],
            "heights": [{"name": "250 см", "price": "35000.00"}],
        },
    },
    {
        "sku": "КДД-180Г",
        "name": 'Крест дубовый "Голгофа" (Светлый, 250 см)',
        "name_part": "Голгофа",
        "group": "Дубовые кресты",
        "sort_order": 3,
        "image": "/catalog/kresty-dub/kdd-180g.jpg",
        "price": "54500.00",
        "options": {
            "colors": ["Светлый"],
            "heights": [{"name": "250 см", "price": "54500.00"}],
            "description": "Дубовый крест из бруса шириной 180мм.",
        },
    },
    {
        "sku": "КДЯ-10",
        "name": 'Крест на могилу из массива ясеня "Православный" (Темный, 250 см)',
        "name_part": "ясеня",
        "group": "Кресты из ясеня",
        "sort_order": 7,
        "image": "/catalog/kresty-yasen/kdy-10.jpg",
        "price": "35000.00",
        "options": {
            "colors": ["Темный"],
            "heights": [{"name": "250 см", "price": "35000.00"}],
        },
    },
]


def sku_key(value):
    return "".join(ch for ch in (value or "").upper().replace("Ё", "Е") if ch.isalnum())


def find_card(Product, section, row):
    key = sku_key(row["sku"])
    for product in Product.objects.exclude(sku=""):
        if sku_key(product.sku) == key:
            return product
    named = Product.objects.filter(section=section, name__icontains=row["name_part"])
    if row["sku"] == "КДЯ-10":
        named = named.filter(name__icontains="Православный")
    return named.first()


def add_cross_photos(apps, schema_editor):
    Product = apps.get_model("crm", "Product")
    Section = apps.get_model("crm", "CatalogSection")
    Group = apps.get_model("crm", "CatalogGroup")
    section = Section.objects.filter(name="Кресты на могилу").first()
    if section is None:
        return
    for row in CARDS:
        group, _created = Group.objects.get_or_create(
            section=section,
            name=row["group"],
            defaults={"sort_order": row["sort_order"]},
        )
        product = find_card(Product, section, row)
        if product is None:
            Product.objects.create(
                section=section,
                group=group,
                sku=row["sku"],
                name=row["name"],
                image=row["image"],
                default_price=Decimal(row["price"]),
                options=row["options"],
                unit="шт",
                is_hidden=False,
                is_test=False,
            )
            continue
        product.image = row["image"]
        product.save(update_fields=["image", "updated_at"])


class Migration(migrations.Migration):
    dependencies = [
        ("crm", "0075_rename_v_class_to_victoria_wreaths"),
    ]

    operations = [
        migrations.RunPython(add_cross_photos, migrations.RunPython.noop),
    ]
