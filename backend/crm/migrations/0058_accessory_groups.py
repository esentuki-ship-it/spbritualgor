from django.db import migrations


GROUPS = (
    (1, "Таблички"),
    (2, "Ленты"),
    (3, "Изделия из мрамора"),
    (4, "Аксессуары"),
    (5, "Фоторамки"),
    (6, "Прочее"),
)

BY_SKU = {
    "Таблички": (
        "Т",
        "ТНН",
        "ТМК-02",
        "ТМК-01",
        "K4",
        "K1-2ч",
        "K1-1с",
        "K3-3 воинский",
        "K3-3",
        "K3-2ч",
        "K3-1с",
        "K2-2ч",
        "K2-1с",
        "K5-2ч",
        "K5-1с",
        "K5-3з",
        "K8",
        "K6-A3-2з",
        "K6-A3-1",
        "K7-A2-3",
        "K7-A2-2з",
        "K7-A2-1",
        "K10-A1",
    ),
    "Ленты": ("ЛС", "ЛЗ"),
    "Изделия из мрамора": (
        "ЛМА-2/4",
        "ЛМРЛ-3/К",
        "ЛМРБ-5/Б",
        "ЛМРБ-5/К",
        "ЛМШ-1",
        "ЛМПВ-1/13 Ч",
        "ЛМПВ-1/13 Б",
        "ЛМПВ-1/13 С",
        "ЛМПВ-2/17 С",
        "ЛМПВ-2/17 Б",
        "ЛМПВ-2/17 Ч",
        "ЛМПВ-3/20 Ч",
        "ЛМПВ-3/20 Б",
        "ЛМПВ-3/20 С",
        "ЛМК-40/У",
        "Г-1/Б",
        "Г-1/К",
        "ЛМРК-3/32Б",
        "ЛМРК-3/32К",
        "ЛМР-2/34Б",
        "ЛМР-2/34К",
        "ЛМА-1/22",
        "ЛММ-1/12",
        "ЛМР-1 С",
        "К-1/Б",
        "ЛМВ-2/22",
        "ЛМР-1 З",
        "ЛМР-1 В",
        "ЛМСО-1",
        "ЛМВ-1/22",
        "ЛМВК-3/35",
        "ВК-01",
        "ЛМСТ-1",
        "ЛМЦ-1",
        "ЛМСТК-3",
        "ЛМЛО-2",
        "ЛМП-1",
        "ЛС-160",
    ),
    "Аксессуары": (
        "УПК-1",
        "НАБЦ-01",
        "ЛАМС",
        "Р-02",
        "ПП-06",
        "ЛАМБ",
        "Р-01",
        "ПД-005",
        "ЛАМБ-1",
        "ВП-001",
        "Р-03",
        "ПО-001",
        "ФД-01",
    ),
    "Фоторамки": ("ФПР-А4", "ФР-А5", "ФР-А4-Э"),
    "Прочее": ("Б-1",),
}

BY_NAME = {
    "Таблички": ("Табличка на крест литая",),
    "Прочее": ("Дополнительная ретушь фото",),
}


def assign_accessory_groups(apps, schema_editor):
    Product = apps.get_model("crm", "Product")
    Section = apps.get_model("crm", "CatalogSection")
    Group = apps.get_model("crm", "CatalogGroup")
    section = Section.objects.filter(name="Аксессуары и фоторамки").first()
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
    for name, titles in BY_NAME.items():
        Product.objects.filter(section=section, sku="", name__in=titles).update(group=groups[name])
    Product.objects.filter(section=section, group__isnull=True).update(group=groups["Прочее"])


class Migration(migrations.Migration):

    dependencies = [
        ("crm", "0057_live_wreaths_and_accessories"),
    ]

    operations = [
        migrations.RunPython(assign_accessory_groups, migrations.RunPython.noop),
    ]
