from django.db import migrations


KEEP = {
    "о-004": "/catalog/odezhda/o-004.jpg",
    "о-004/5": "/catalog/odezhda/o-004-5.jpg",
    "о-018": "/catalog/odezhda/o-018.jpg",
    "о-019": "/catalog/odezhda/o-019.jpg",
    "о-020": "/catalog/odezhda/o-020.jpg",
    "ОМ": "/catalog/odezhda/om.jpg",
}

COLORS = [
    "Бежевый",
    "Бордо",
    "Голубой",
    "Зелёный",
    "Коричневый",
    "Розовый",
    "Светло-зеленый",
    "Синий",
    "Сиреневый",
    "Темно-зеленый",
    "Фиолетовый",
]


def keep_clothing_with_photos(apps, schema_editor):
    Product = apps.get_model("crm", "Product")
    for product in Product.objects.filter(section__name="Одежда ритуальная"):
        image = KEEP.get(product.sku)
        if image:
            product.image = image
            product.is_hidden = False
            product.group = None
            product.options = {"colors": COLORS} if product.sku == "о-004" else {}
        else:
            product.is_hidden = True
        product.save()


class Migration(migrations.Migration):

    dependencies = [
        ("crm", "0024_clothing"),
    ]

    operations = [
        migrations.RunPython(keep_clothing_with_photos, migrations.RunPython.noop),
    ]
