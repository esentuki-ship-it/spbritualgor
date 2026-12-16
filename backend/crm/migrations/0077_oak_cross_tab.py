from django.db import migrations


SKUS = ("КДЛ-120", "КДЯ-04", "КДД-180Г", "КДЯ-10")
EXTRA_GROUPS = ("Кресты из лиственницы", "Кресты из ясеня")


def sku_key(value):
    return "".join(ch for ch in (value or "").upper().replace("Ё", "Е") if ch.isalnum())


def move_to_oak(apps, schema_editor):
    Product = apps.get_model("crm", "Product")
    Section = apps.get_model("crm", "CatalogSection")
    Group = apps.get_model("crm", "CatalogGroup")
    section = Section.objects.filter(name="Кресты на могилу").first()
    if section is None:
        return
    oak, _created = Group.objects.get_or_create(
        section=section,
        name="Дубовые кресты",
        defaults={"sort_order": 3},
    )
    wanted = {sku_key(sku) for sku in SKUS}
    for product in Product.objects.exclude(sku=""):
        if sku_key(product.sku) not in wanted:
            continue
        product.section = section
        product.group = oak
        product.save(update_fields=["section", "group", "updated_at"])
    for name in EXTRA_GROUPS:
        group = Group.objects.filter(section=section, name=name).first()
        if group is None or Product.objects.filter(group=group).exists():
            continue
        group.delete()


class Migration(migrations.Migration):
    dependencies = [
        ("crm", "0076_cross_photos"),
    ]

    operations = [
        migrations.RunPython(move_to_oak, migrations.RunPython.noop),
    ]
