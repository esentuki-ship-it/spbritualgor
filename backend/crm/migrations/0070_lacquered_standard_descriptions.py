import json
from pathlib import Path

from django.db import migrations

FALLBACK = "Деревянный лакированный гроб."


def source_rows():
    path = Path(__file__).resolve().parents[1] / "data" / "lacquered_standard_descriptions.json"
    return json.loads(path.read_text(encoding="utf-8"))


def apply_supplier_descriptions(apps, schema_editor):
    Product = apps.get_model("crm", "Product")
    for sku, row in source_rows().items():
        product = Product.objects.filter(sku=sku).order_by("id").first()
        if product is None:
            continue
        options = dict(product.options or {})
        options["description"] = row["description"]
        options["crematorium"] = bool(row["crematorium"])
        product.options = options
        product.save(update_fields=["options"])


def restore_generic_descriptions(apps, schema_editor):
    Product = apps.get_model("crm", "Product")
    for sku in source_rows():
        product = Product.objects.filter(sku=sku).order_by("id").first()
        if product is None:
            continue
        options = dict(product.options or {})
        options["description"] = FALLBACK
        options["crematorium"] = True
        product.options = options
        product.save(update_fields=["options"])


class Migration(migrations.Migration):
    dependencies = [
        ("crm", "0069_coffin_descriptions"),
    ]

    operations = [
        migrations.RunPython(apply_supplier_descriptions, restore_generic_descriptions),
    ]
