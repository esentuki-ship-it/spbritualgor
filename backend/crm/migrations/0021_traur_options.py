from decimal import Decimal

from django.db import migrations


TRAUR_OPTIONS = {
    "colors": [
        "Белый",
        "Бордо",
        "Голубой",
        "Зелёный",
        "Золотой",
        "Изумрудный",
        "Красный",
        "Розовый",
        "Синий",
        "Фиолетовый",
        "Черный",
    ],
    "lengths": ["1.70", "1.80", "1.90", "2.00", "2.10"],
    "sizes": [
        {"name": "Колода", "price": "19600.00"},
        {"name": "Спецколода", "price": "21700.00"},
        {"name": "Стандарт", "price": "18500.00"},
    ],
}


def add_traur_options(apps, schema_editor):
    Product = apps.get_model("crm", "Product")
    product = Product.objects.filter(sku="ГА-08/1").first()
    if product is None:
        return
    product.options = TRAUR_OPTIONS
    product.default_price = Decimal("18500.00")
    product.save()


class Migration(migrations.Migration):

    dependencies = [
        ("crm", "0020_hide_coffins_without_photos"),
    ]

    operations = [
        migrations.RunPython(add_traur_options, migrations.RunPython.noop),
    ]
