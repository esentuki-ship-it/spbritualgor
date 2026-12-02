from django.db import migrations


KEEP = {
    "Вис-06": "/catalog/venki/vis-06.jpg",
    "Вис-08": "/catalog/venki/vis-08.jpg",
    "Вис-09": "/catalog/venki/vis-09.jpg",
    "Вис-11": "/catalog/venki/vis-11.jpg",
    "Вис-12": "/catalog/venki/vis-12.jpg",
}


def keep_standard_wreaths_with_photos(apps, schema_editor):
    Product = apps.get_model("crm", "Product")
    for product in Product.objects.filter(group__name="Венки Стандарт"):
        image = KEEP.get(product.sku)
        if image:
            product.image = image
            product.is_hidden = False
        else:
            product.is_hidden = True
        product.save()


class Migration(migrations.Migration):

    dependencies = [
        ("crm", "0034_standard_wreaths"),
    ]

    operations = [
        migrations.RunPython(keep_standard_wreaths_with_photos, migrations.RunPython.noop),
    ]
