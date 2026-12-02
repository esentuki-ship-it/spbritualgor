from django.db import migrations, models


FABRIC_OPTIONS = {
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
        {"name": "Колода", "price": "9200.00"},
        {"name": "Спецколода", "price": "11300.00"},
        {"name": "Стандарт", "price": "8100.00"},
    ],
    "description": (
        "Подходит в крематорий\n"
        "Размеры:\n"
        "Стандарт до 52 размера одежды\n"
        "Колода (полуторный) 52-58 размер одежды\n"
        "Спецколода (двойной) 58-62 размер одежды\n"
        "Не Подходит в крематорий\n"
        "Домовина от 62 размера одежды"
    ),
}


def add_fabric_coffin(apps, schema_editor):
    Section = apps.get_model("crm", "CatalogSection")
    Group = apps.get_model("crm", "CatalogGroup")
    Product = apps.get_model("crm", "Product")
    section = Section.objects.filter(name="Гробы").first()
    if section is None:
        return
    group, _created = Group.objects.get_or_create(
        section=section,
        name="Гробы обитые тканью",
        defaults={"sort_order": 1},
    )
    product = Product.objects.filter(name="Гроб обитый тканью", group=group).first()
    fields = {
        "section": section,
        "group": group,
        "name": "Гроб обитый тканью",
        "image": "/catalog/groby-obitye-tkanyu/grob.jpg",
        "default_price": "8100.00",
        "options": FABRIC_OPTIONS,
        "is_test": False,
        "unit": "",
        "sku": "",
    }
    if product is None:
        Product.objects.create(**fields)
        return
    for key, value in fields.items():
        setattr(product, key, value)
    product.save()


class Migration(migrations.Migration):

    dependencies = [
        ("crm", "0016_morgue_list"),
    ]

    operations = [
        migrations.AddField(
            model_name="product",
            name="options",
            field=models.JSONField(blank=True, default=dict, verbose_name="выбор цвета, длины и полноты"),
        ),
        migrations.RunPython(add_fabric_coffin, migrations.RunPython.noop),
    ]
