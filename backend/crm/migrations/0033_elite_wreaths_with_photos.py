from django.db import migrations


KEEP = {
    "Виэ-01": "/catalog/venki/vie-01.jpg",
    "Виэ-02": "/catalog/venki/vie-02.jpg",
    "Виэ-03": "/catalog/venki/vie-03.jpg",
    "Виэ-04": "/catalog/venki/vie-04.jpg",
    "Виэ-10": "/catalog/venki/vie-10.jpg",
    "Виэ-14": "/catalog/venki/vie-14.jpg",
    "Виэ-15": "/catalog/venki/vie-15.jpg",
    "Виэ-17": "/catalog/venki/vie-17.jpg",
    "Виэ-18": "/catalog/venki/vie-18.jpg",
    "Виэ-19": "/catalog/venki/vie-19.jpg",
    "Виэ-20": "/catalog/venki/vie-20.jpg",
    "Виэ-22": "/catalog/venki/vie-22.jpg",
    "Виэ-23": "/catalog/venki/vie-23.jpg",
    "Виэ-25": "/catalog/venki/vie-25.jpg",
    "Виэ-27": "/catalog/venki/vie-27.jpg",
    "Вив-01": "/catalog/venki/viv-01.jpg",
    "Вив-03": "/catalog/venki/viv-03.jpg",
}


def keep_wreaths_with_photos(apps, schema_editor):
    Product = apps.get_model("crm", "Product")
    Group = apps.get_model("crm", "CatalogGroup")
    group = Group.objects.filter(section__name="Венки ритуальные", name="Элитные венки").first()
    for product in Product.objects.filter(section__name="Венки ритуальные"):
        image = KEEP.get(product.sku)
        if image:
            product.image = image
            product.is_hidden = False
            if group is not None:
                product.group = group
        else:
            product.is_hidden = True
        product.save()


class Migration(migrations.Migration):

    dependencies = [
        ("crm", "0032_elite_wreaths"),
    ]

    operations = [
        migrations.RunPython(keep_wreaths_with_photos, migrations.RunPython.noop),
    ]
