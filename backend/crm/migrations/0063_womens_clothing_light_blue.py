from django.db import migrations


COLOR = "Голубой"


def add_light_blue(apps, schema_editor):
    Product = apps.get_model("crm", "Product")
    product = Product.objects.filter(sku="о-004").first()
    if product is None:
        return
    options = dict(product.options or {})
    colors = [str(item) for item in (options.get("colors") or [])]
    if COLOR in colors:
        return
    insert_at = len(colors)
    for index, name in enumerate(colors):
        if name.casefold() > COLOR.casefold():
            insert_at = index
            break
    colors.insert(insert_at, COLOR)
    options["colors"] = colors
    product.options = options
    product.save(update_fields=["options"])


class Migration(migrations.Migration):

    dependencies = [
        ("crm", "0062_order_editing_lock"),
    ]

    operations = [
        migrations.RunPython(add_light_blue, migrations.RunPython.noop),
    ]
