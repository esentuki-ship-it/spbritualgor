from django.db import migrations

ZINC_GROUP = "Гробы цинковые"


def mark_wooden_coffins(apps, schema_editor):
    Product = apps.get_model("crm", "Product")
    rows = Product.objects.filter(section__name="Гробы").exclude(group__name=ZINC_GROUP)
    for product in rows.iterator():
        options = dict(product.options or {})
        if options.get("crematorium") is True:
            continue
        options["crematorium"] = True
        product.options = options
        product.save(update_fields=["options"])


def unmark_wooden_coffins(apps, schema_editor):
    Product = apps.get_model("crm", "Product")
    rows = Product.objects.filter(section__name="Гробы").exclude(group__name=ZINC_GROUP)
    for product in rows.iterator():
        options = dict(product.options or {})
        if "crematorium" not in options:
            continue
        options.pop("crematorium")
        product.options = options
        product.save(update_fields=["options"])


class Migration(migrations.Migration):
    dependencies = [
        ("crm", "0067_metal_coffin_twist"),
    ]

    operations = [
        migrations.RunPython(mark_wooden_coffins, unmark_wooden_coffins),
    ]
