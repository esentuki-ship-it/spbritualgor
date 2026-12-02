from django.db import migrations


KEEP = {
    "ПР-104": "/catalog/tekstil-v-grob/pr-104.jpg",
    "ПР-105": "/catalog/tekstil-v-grob/pr-105.jpg",
    "ПР-009": "/catalog/tekstil-v-grob/pr-009.jpg",
    "ПР-047": "/catalog/tekstil-v-grob/pr-047.jpg",
    "ПР-103": "/catalog/tekstil-v-grob/pr-103.jpg",
    "ПР-022": "/catalog/tekstil-v-grob/pr-022.jpg",
    "ПР-041": "/catalog/tekstil-v-grob/pr-041.jpg",
    "ПР-019": "/catalog/tekstil-v-grob/pr-019.jpg",
    "ПР-010": "/catalog/tekstil-v-grob/pr-010.jpg",
    "ПР-106": "/catalog/tekstil-v-grob/pr-106.jpg",
    "ПИБ-1": "/catalog/tekstil-v-grob/pib-1.jpg",
    "ПВИ-1": "/catalog/tekstil-v-grob/pvi-1.jpg",
    "ПР-044": "/catalog/tekstil-v-grob/pr-044.jpg",
    "ПГЕ-1": "/catalog/tekstil-v-grob/pge-1.jpg",
    "БА-1": "/catalog/tekstil-v-grob/ba-1.jpg",
    "ПГ-1": "/catalog/tekstil-v-grob/pg-1.jpg",
}

OPTIONS = {
    "ПР-047": {"colors": ["Белый (Серебро)", "Золотой"]},
    "ПР-041": {"colors": ["Золотой", "Серебряный"]},
}


def keep_textile_with_photos(apps, schema_editor):
    Product = apps.get_model("crm", "Product")
    Section = apps.get_model("crm", "CatalogSection")
    Group = apps.get_model("crm", "CatalogGroup")
    section = Section.objects.filter(name="Текстиль в гроб").first()
    if section is None:
        return
    group, _created = Group.objects.get_or_create(
        section=section,
        name="Комплекты",
        defaults={"sort_order": 1},
    )
    for product in Product.objects.filter(section=section):
        image = KEEP.get(product.sku)
        if image:
            product.group = group
            product.image = image
            product.is_hidden = False
            product.options = OPTIONS.get(product.sku, {})
        else:
            product.is_hidden = True
        product.save()


class Migration(migrations.Migration):

    dependencies = [
        ("crm", "0022_textile_sets"),
    ]

    operations = [
        migrations.RunPython(keep_textile_with_photos, migrations.RunPython.noop),
    ]
