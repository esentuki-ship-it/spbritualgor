from django.db import migrations


KEEP = {
    "КДС-01": "/catalog/kresty-sosnovye/kds-01.jpg",
    "КДС-10": "/catalog/kresty-sosnovye/kds-10.jpg",
    "КДС-04": "/catalog/kresty-sosnovye/kds-04.jpg",
    "КДС-54": "/catalog/kresty-sosnovye/kds-54.jpg",
    "КДС-17": "/catalog/kresty-sosnovye/kds-17.jpg",
    "КДС-16": "/catalog/kresty-sosnovye/kds-16.jpg",
    "КДЦУ-2": "/catalog/kresty-sosnovye/kdtsu-2.jpg",
    "КДЦУ-3": "/catalog/kresty-sosnovye/kdtsu-3.jpg",
    "КДЦУ-1": "/catalog/kresty-sosnovye/kdtsu-1.jpg",
    "КДС-169": "/catalog/kresty-sosnovye/kds-169.jpg",
    "КДЭ-03": "/catalog/kresty-sosnovye/kde-03.jpg",
    "КДС-166": "/catalog/kresty-sosnovye/kds-166.jpg",
    "КДЭ-03К": "/catalog/kresty-sosnovye/kde-03k.jpg",
}

LIGHT_DARK = ["Светлый", "Темный"]
OPTIONS = {
    "КДС-01": {"colors": LIGHT_DARK},
    "КДС-10": {"colors": LIGHT_DARK},
    "КДС-04": {"colors": LIGHT_DARK},
    "КДС-54": {"colors": LIGHT_DARK},
    "КДС-17": {"colors": LIGHT_DARK},
    "КДС-16": {"colors": LIGHT_DARK},
    "КДС-169": {"colors": ["Темный, Богородица", "Темный, Иисус"]},
}


def keep_pine_crosses_with_photos(apps, schema_editor):
    Product = apps.get_model("crm", "Product")
    Section = apps.get_model("crm", "CatalogSection")
    Group = apps.get_model("crm", "CatalogGroup")
    section = Section.objects.filter(name="Кресты на могилу").first()
    if section is None:
        return
    group, _created = Group.objects.get_or_create(
        section=section,
        name="Сосновые кресты",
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
        ("crm", "0026_pine_crosses"),
    ]

    operations = [
        migrations.RunPython(keep_pine_crosses_with_photos, migrations.RunPython.noop),
    ]
