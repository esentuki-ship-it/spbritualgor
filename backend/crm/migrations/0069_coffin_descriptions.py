from django.db import migrations

NOTE = "Не подходит в крематорий."

GROUP_TEXT = {
    "Гробы обитые тканью": "Деревянный гроб с тканевой обивкой.",
    "Гробы комбинированные": "Деревянный комбинированный гроб.",
    "Гробы лакированные стандартные": "Деревянный лакированный гроб.",
    "Гробы лакированные белые": "Деревянный лакированный гроб белого цвета.",
    "Гробы лакированные колоды (полуторные)": "Деревянный лакированный гроб, колода.",
    "Гробы лакированные спецколоды (двойные)": "Деревянный лакированный гроб, спецколода.",
    "Гробы двухкрышечные": "Деревянный двухкрышечный гроб.",
    "Гробы элитные": "Деревянный элитный гроб.",
    "Гробы детские": "Деревянный детский гроб.",
    "Гробы мусульманские": "Деревянный гроб без обивки и лака.",
    "Уценка": "Деревянный гроб.",
    "Гробы цинковые": "Цинковый ящик для перевозки.",
}


def coffin_description(product):
    name = (product.name or "").lower()
    if product.sku == "ГБ-15" or "мусульман" in name:
        body = "Деревянная заготовка без обивки."
    else:
        group = product.group.name if product.group_id else ""
        body = GROUP_TEXT.get(group, "Гроб.")
    suitable = (product.options or {}).get("crematorium") is True
    if suitable or NOTE in body:
        return body
    return f"{body} {NOTE}"


def add_coffin_descriptions(apps, schema_editor):
    Product = apps.get_model("crm", "Product")
    rows = Product.objects.filter(section__name="Гробы").select_related("group")
    for product in rows.iterator():
        options = dict(product.options or {})
        options["description"] = coffin_description(product)
        product.options = options
        product.save(update_fields=["options"])


def remove_coffin_descriptions(apps, schema_editor):
    Product = apps.get_model("crm", "Product")
    rows = Product.objects.filter(section__name="Гробы")
    for product in rows.iterator():
        options = dict(product.options or {})
        if "description" not in options:
            continue
        options.pop("description")
        product.options = options
        product.save(update_fields=["options"])


class Migration(migrations.Migration):
    dependencies = [
        ("crm", "0068_coffin_crematorium_mark"),
    ]

    operations = [
        migrations.RunPython(add_coffin_descriptions, remove_coffin_descriptions),
    ]
