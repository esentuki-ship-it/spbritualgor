from django.db import migrations


KEEP = {
    "УПБ-007": "/catalog/urny/upb-007.jpg",
    "УПБ-003": "/catalog/urny/upb-003.jpg",
    "УПЧ-001": "/catalog/urny/upch-001.jpg",
    "УРД-БЗ.1": "/catalog/urny/urd-bz-1.jpg",
    "УРД-БЗ": "/catalog/urny/urd-bz.jpg",
    "УРД-2/6Л": "/catalog/urny/urd-2-6l.jpg",
    "УКР-2": "/catalog/urny/ukr-2.jpg",
    "УКР-1": "/catalog/urny/ukr-1.jpg",
    "УРД-9.1": "/catalog/urny/urd-9-1.jpg",
    "УРД-4/4Л": "/catalog/urny/urd-4-4l.jpg",
    "УРД-4/4Э": "/catalog/urny/urd-4-4e.jpg",
    "ЛМУ-1/24 Ч": "/catalog/urny/lmu-1-24-ch.jpg",
    "ЛМУ-1/24 М": "/catalog/urny/lmu-1-24-m.jpg",
    "ЛМУ-1/24 Б": "/catalog/urny/lmu-1-24-b.jpg",
    "ЛМУ-1/24 МБ": "/catalog/urny/lmu-1-24-mb.jpg",
    "ЛМУ-6/24п ЗИ": "/catalog/urny/lmu-6-24p-zi.jpg",
    "МО-1КРВ": "/catalog/urny/mo-1krv.jpg",
    "МО-АВ": "/catalog/urny/mo-av.jpg",
    "ОБ-1": "/catalog/urny/ob-1.jpg",
}

OPTIONS = {
    "УРД-2/6Л": {"colors": ["Светлый", "Серебро", "Темный"]},
    "УРД-4/4Л": {"colors": ["Светлый", "Темный"]},
}


def keep_urns_with_photos(apps, schema_editor):
    Product = apps.get_model("crm", "Product")
    for product in Product.objects.filter(section__name="Урны для праха"):
        image = KEEP.get(product.sku)
        if image:
            product.image = image
            product.is_hidden = False
            product.group = None
            product.options = OPTIONS.get(product.sku, {})
        else:
            product.is_hidden = True
        product.save()


class Migration(migrations.Migration):

    dependencies = [
        ("crm", "0028_urns"),
    ]

    operations = [
        migrations.RunPython(keep_urns_with_photos, migrations.RunPython.noop),
    ]
