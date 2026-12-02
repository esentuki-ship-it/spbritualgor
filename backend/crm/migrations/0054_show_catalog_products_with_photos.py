from django.db import migrations


def show_catalog_products_with_photos(apps, schema_editor):
    Product = apps.get_model("crm", "Product")
    Section = apps.get_model("crm", "CatalogSection")
    Group = apps.get_model("crm", "CatalogGroup")

    catalog_products = Product.objects.filter(section__isnull=False)
    catalog_products.exclude(image="").update(is_hidden=False)
    catalog_products.filter(image="").update(is_hidden=True)

    textile = Section.objects.filter(name="Текстиль в гроб").first()
    if textile is None:
        return
    sets, _created = Group.objects.get_or_create(
        section=textile,
        name="Комплекты",
        defaults={"sort_order": 1},
    )
    Product.objects.filter(section=textile).exclude(image="").update(group=sets)


class Migration(migrations.Migration):

    dependencies = [
        ("crm", "0053_v_class_skoba_el_wreath"),
    ]

    operations = [
        migrations.RunPython(show_catalog_products_with_photos, migrations.RunPython.noop),
    ]
