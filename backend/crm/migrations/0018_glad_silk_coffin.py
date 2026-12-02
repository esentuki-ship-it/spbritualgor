from django.db import migrations


def rename_fabric_coffin(apps, schema_editor):
    Product = apps.get_model("crm", "Product")
    Group = apps.get_model("crm", "CatalogGroup")
    groups = list(Group.objects.filter(name="Гробы обитые тканью", section__name="Гробы").order_by("id"))
    keeper = groups[0] if groups else None
    for extra in groups[1:]:
        Product.objects.filter(group=extra).update(group=keeper)
        extra.delete()
    product = Product.objects.filter(group=keeper).order_by("id").first() if keeper else None
    if product is None:
        product = Product.objects.filter(name="Гроб обитый тканью").first()
    if product is None:
        return
    product.name = '"Гладь" шелк'
    product.sku = "гш-01"
    product.save(update_fields=["name", "sku", "updated_at"])


class Migration(migrations.Migration):

    dependencies = [
        ("crm", "0017_fabric_coffin"),
    ]

    operations = [
        migrations.RunPython(rename_fabric_coffin, migrations.RunPython.noop),
    ]
