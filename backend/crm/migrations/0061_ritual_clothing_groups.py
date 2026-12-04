from django.db import migrations


GROUPS = (
    (1, "Мужская одежда"),
    (2, "Женская одежда"),
    (3, "Тапочки"),
)

BY_SKU = {
    "Мужская одежда": (
        "о-010",
        "ОГ",
        "о-009",
        "о-008",
        "О-006",
        "О-004/1",
        "о-004/5",
        "о-004/4",
        "о-004/2",
        "о-004/6",
        "ОМ",
    ),
    "Женская одежда": (
        "о-014",
        "о-015",
        "о-013",
        "КПБ-01",
        "о-012/7",
        "о-004",
        "о-012/4",
        "о-012/2",
        "о-012/5",
        "о-012/6",
        "ОП-01",
        "оп-02",
        "ОП-003",
        "о-021",
    ),
    "Тапочки": (
        "о-018",
        "о-019",
        "о-020",
    ),
}


def assign_clothing_groups(apps, schema_editor):
    Product = apps.get_model("crm", "Product")
    Section = apps.get_model("crm", "CatalogSection")
    Group = apps.get_model("crm", "CatalogGroup")
    section = Section.objects.filter(name="Одежда ритуальная").first()
    if section is None:
        return
    groups = {}
    for sort_order, name in GROUPS:
        group, _created = Group.objects.get_or_create(
            section=section,
            name=name,
            defaults={"sort_order": sort_order},
        )
        if group.sort_order != sort_order:
            group.sort_order = sort_order
            group.save(update_fields=["sort_order"])
        groups[name] = group
    for name, skus in BY_SKU.items():
        Product.objects.filter(section=section, sku__in=skus).update(group=groups[name])


class Migration(migrations.Migration):

    dependencies = [
        ("crm", "0060_v_class_wreath_cards"),
    ]

    operations = [
        migrations.RunPython(assign_clothing_groups, migrations.RunPython.noop),
    ]
