import json
from decimal import Decimal
from pathlib import Path

from django.db import migrations


NEW_GROUPS = (
    "Металлические кресты",
    "Дубовые кресты",
    "Мусульманские столбики",
    "Бюджетные кресты",
    "Подушки",
    "Покрывала",
    "Постель",
    "Букеты",
    "Корзины",
    "Гирлянды",
    "Венки Эконом",
    "Венки Заказ",
)


def load_gap(apps, schema_editor):
    Product = apps.get_model("crm", "Product")
    Section = apps.get_model("crm", "CatalogSection")
    Group = apps.get_model("crm", "CatalogGroup")
    path = Path(__file__).resolve().parent.parent / "data" / "grs_gap.json"
    rows = json.loads(path.read_text(encoding="utf-8"))
    for row in rows:
        section = Section.objects.filter(name=row["section"]).first()
        if section is None:
            continue
        group, _created = Group.objects.get_or_create(
            section=section,
            name=row["group"],
            defaults={"sort_order": row["sort_order"]},
        )
        if Product.objects.filter(sku=row["sku"]).exists():
            continue
        description = (row.get("description") or "").strip()
        Product.objects.create(
            section=section,
            group=group,
            sku=row["sku"],
            name=row["name"],
            image=row["image"],
            default_price=Decimal(row["price"]),
            options={"description": description} if description else {},
            is_hidden=False,
            is_test=False,
            unit="",
        )


def remove_gap(apps, schema_editor):
    Product = apps.get_model("crm", "Product")
    Group = apps.get_model("crm", "CatalogGroup")
    path = Path(__file__).resolve().parent.parent / "data" / "grs_gap.json"
    rows = json.loads(path.read_text(encoding="utf-8"))
    Product.objects.filter(sku__in=[row["sku"] for row in rows]).delete()
    for group in Group.objects.filter(name__in=NEW_GROUPS):
        if not group.products.exists():
            group.delete()


class Migration(migrations.Migration):
    dependencies = [
        ("crm", "0072_urn_materials_and_company_label"),
    ]

    operations = [
        migrations.RunPython(load_gap, remove_gap),
    ]
