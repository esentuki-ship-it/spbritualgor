from django.db import migrations, models


GROUPS = (
    (1, "Пластик"),
    (2, "Дерево"),
    (3, "Керамика"),
    (4, "Прочее"),
)


def material_name(product):
    options = product.options or {}
    description = options.get("description") if isinstance(options, dict) else ""
    text = f"{product.name or ''} {description or ''}".lower().replace("ё", "е")
    sku = product.sku or ""
    if "пластик" in text:
        return "Пластик"
    if any(word in text for word in ("древесин", "деревян", "шпон", "мдф")):
        return "Дерево"
    if sku.startswith("УКР") or sku.startswith("ЛМУ"):
        return "Керамика"
    return "Прочее"


def assign_urn_materials(apps, schema_editor):
    Product = apps.get_model("crm", "Product")
    Section = apps.get_model("crm", "CatalogSection")
    Group = apps.get_model("crm", "CatalogGroup")
    section = Section.objects.filter(name="Урны для праха").first()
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
    for product in Product.objects.filter(section=section):
        product.group = groups[material_name(product)]
        product.save(update_fields=["group"])


def clear_urn_materials(apps, schema_editor):
    Product = apps.get_model("crm", "Product")
    Section = apps.get_model("crm", "CatalogSection")
    Group = apps.get_model("crm", "CatalogGroup")
    section = Section.objects.filter(name="Урны для праха").first()
    if section is None:
        return
    names = [name for _order, name in GROUPS]
    Product.objects.filter(section=section, group__name__in=names).update(group=None)
    Group.objects.filter(section=section, name__in=names).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("crm", "0071_grs_catalog_descriptions"),
    ]

    operations = [
        migrations.AlterField(
            model_name="order",
            name="origin_kind",
            field=models.CharField(
                blank=True,
                choices=[
                    ("own", "свой заказ"),
                    ("walk_in", "пешеход"),
                    ("company", "заказ компании"),
                ],
                max_length=32,
                verbose_name="источник заказа",
            ),
        ),
        migrations.RunPython(assign_urn_materials, clear_urn_materials),
    ]
