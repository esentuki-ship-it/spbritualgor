from django.db import migrations


KEEP = {
    "ЯЦД": "/catalog/groby-tsinkovye/yatsd.jpg",
    "ЯЦТ": "/catalog/groby-tsinkovye/yatst.jpg",
    "ЯЦС/У": "/catalog/groby-tsinkovye/yatss-u.jpg",
    "ЯЦС": "/catalog/groby-tsinkovye/yatss.jpg",
    "ЯЦК (ЯЦ-004)": "/catalog/groby-tsinkovye/yatsk-yats-004.jpg",
}


def show_all_zinc_coffins(apps, schema_editor):
    Product = apps.get_model("crm", "Product")
    for product in Product.objects.filter(group__name="Гробы цинковые"):
        image = KEEP.get(product.sku)
        if image:
            product.image = image
        product.is_hidden = False
        product.save()


class Migration(migrations.Migration):

    dependencies = [
        ("crm", "0042_zinc_coffins"),
    ]

    operations = [
        migrations.RunPython(show_all_zinc_coffins, migrations.RunPython.noop),
    ]
