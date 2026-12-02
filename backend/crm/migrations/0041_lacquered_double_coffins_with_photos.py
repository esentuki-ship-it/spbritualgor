from django.db import migrations


KEEP = {
    "ФС-СК-4": "/catalog/groby-lakirovannye-spetskolody/fs-sk-4.jpg",
}


def keep_double_coffins_with_photos(apps, schema_editor):
    Product = apps.get_model("crm", "Product")
    for product in Product.objects.filter(group__name="Гробы лакированные спецколоды (двойные)"):
        image = KEEP.get(product.sku)
        if image:
            product.image = image
            product.is_hidden = False
        else:
            product.is_hidden = True
        product.save()


class Migration(migrations.Migration):

    dependencies = [
        ("crm", "0040_lacquered_double_coffins"),
    ]

    operations = [
        migrations.RunPython(keep_double_coffins_with_photos, migrations.RunPython.noop),
    ]
