from django.db import migrations


KEEP = {
    "Т": "/catalog/tablichki/t.jpg",
    "K1-2ч": "/catalog/tablichki/k1-2ch.jpg",
    "K1-1с": "/catalog/tablichki/k1-1s.jpg",
    "K3-3 воинский": "/catalog/tablichki/k3-3-voinskiy.jpg",
    "K3-3": "/catalog/tablichki/k3-3.jpg",
    "K3-1с": "/catalog/tablichki/k3-1s.jpg",
    "K2-2ч": "/catalog/tablichki/k2-2ch.jpg",
    "K2-1с": "/catalog/tablichki/k2-1s.jpg",
    "K5-2ч": "/catalog/tablichki/k5-2ch.jpg",
    "K5-1с": "/catalog/tablichki/k5-1s.jpg",
    "K5-3з": "/catalog/tablichki/k5-3z.jpg",
}


def keep_plaques_with_photos(apps, schema_editor):
    Product = apps.get_model("crm", "Product")
    for product in Product.objects.filter(section__name="Аксессуары и фоторамки"):
        image = KEEP.get(product.sku)
        if image:
            product.image = image
            product.is_hidden = False
            product.group = None
            product.options = {}
        else:
            product.is_hidden = True
        product.save()


class Migration(migrations.Migration):

    dependencies = [
        ("crm", "0030_plaques"),
    ]

    operations = [
        migrations.RunPython(keep_plaques_with_photos, migrations.RunPython.noop),
    ]
