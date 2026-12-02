from django.db import migrations


KEEP = {
    "ФТРК-6": "/catalog/groby-lakirovannye-kolody/ftrk-6.jpg",
    "ФСК-4": "/catalog/groby-lakirovannye-kolody/fsk-4.jpg",
    "ФПУК-4": "/catalog/groby-lakirovannye-kolody/fpuk-4.jpg",
    "ФКЛК-6 С/Т": "/catalog/groby-lakirovannye-kolody/fklk-6-s-t.jpg",
    "ФСИК-6В": "/catalog/groby-lakirovannye-kolody/fsik-6v.jpg",
    "ФВРК-6": "/catalog/groby-lakirovannye-kolody/fvrk-6.jpg",
    "ФБК-6 ТМ/СМ/ТГ/СГ": "/catalog/groby-lakirovannye-kolody/fbk-6-tm-sm-tg-sg.jpg",
}


def keep_half_coffins_with_photos(apps, schema_editor):
    Product = apps.get_model("crm", "Product")
    for product in Product.objects.filter(group__name="Гробы лакированные колоды (полуторные)"):
        image = KEEP.get(product.sku)
        if image:
            product.image = image
            product.is_hidden = False
        else:
            product.is_hidden = True
        product.save()


class Migration(migrations.Migration):

    dependencies = [
        ("crm", "0038_lacquered_half_coffins"),
    ]

    operations = [
        migrations.RunPython(keep_half_coffins_with_photos, migrations.RunPython.noop),
    ]
