import json
import re
from pathlib import Path

from django.db import migrations

VERDICT = re.compile(r"не\s+подходит|подходит")
NOTE = "Не подходит в крематорий."
GROUP_TEXT = {
    "Гробы обитые тканью": "Деревянный гроб с тканевой обивкой.",
    "Гробы комбинированные": "Деревянный комбинированный гроб.",
    "Гробы лакированные стандартные": "Деревянный лакированный гроб.",
    "Гробы лакированные белые": "Деревянный лакированный гроб белого цвета.",
    "Гробы лакированные колоды (полуторные)": "Деревянный лакированный гроб, колода.",
    "Гробы лакированные спецколоды (двойные)": "Деревянный лакированный гроб, спецколода.",
    "Гробы двухкрышечные": "Деревянный двухкрышечный гроб.",
    "Гробы элитные": "Деревянный элитный гроб.",
    "Гробы детские": "Деревянный детский гроб.",
    "Гробы мусульманские": "Деревянный гроб без обивки и лака.",
    "Уценка": "Деревянный гроб.",
    "Гробы цинковые": "Цинковый ящик для перевозки.",
}
# These catalog rows have no article. The supplier page name matches exactly.
NAME_TEXT = {
    "Дополнительная ретушь фото": "Дополнительная ретушь фото",
    "Табличка на крест литая": "Табличка на крест литая",
}


def descriptions():
    path = Path(__file__).resolve().parents[1] / "data" / "grs_descriptions.json"
    return json.loads(path.read_text(encoding="utf-8"))


def lacquered_rows():
    path = Path(__file__).resolve().parents[1] / "data" / "lacquered_standard_descriptions.json"
    return json.loads(path.read_text(encoding="utf-8"))


def crematorium_from_text(text):
    """Supplier verdict only. The first phrase that mentions a crematorium decides the mark."""
    lowered = text.lower().replace("ё", "е")
    for match in VERDICT.finditer(lowered):
        window = lowered[match.start() : match.start() + 120]
        if "кремат" in window or "кремац" in window:
            return not match.group(0).startswith("не")
    return None


def previous_coffin_text(product):
    name = (product.name or "").lower()
    if product.sku == "ГБ-15" or "мусульман" in name:
        return "Деревянная заготовка без обивки."
    group = product.group.name if product.group_id else ""
    body = GROUP_TEXT.get(group, "Гроб.")
    if group == "Гробы цинковые":
        return f"{body} {NOTE}"
    return body


def apply_supplier_descriptions(apps, schema_editor):
    Product = apps.get_model("crm", "Product")
    for sku, text in descriptions().items():
        verdict = crematorium_from_text(text)
        for product in Product.objects.filter(sku=sku):
            options = dict(product.options or {})
            options["description"] = text
            if verdict is not None:
                options["crematorium"] = verdict
            product.options = options
            product.save(update_fields=["options"])
    for name, text in NAME_TEXT.items():
        for product in Product.objects.filter(name=name, sku=""):
            options = dict(product.options or {})
            options["description"] = text
            product.options = options
            product.save(update_fields=["options"])


def restore_previous_descriptions(apps, schema_editor):
    Product = apps.get_model("crm", "Product")
    lacquered = lacquered_rows()
    for sku in descriptions():
        for product in Product.objects.filter(sku=sku).select_related("group"):
            options = dict(product.options or {})
            section = product.section.name if product.section_id else ""
            group = product.group.name if product.group_id else ""
            if sku in lacquered:
                options["description"] = lacquered[sku]["description"]
                options["crematorium"] = bool(lacquered[sku]["crematorium"])
            elif section == "Гробы" and group == "Гробы цинковые":
                options.pop("crematorium", None)
                options["description"] = previous_coffin_text(product)
            elif section == "Гробы":
                options["crematorium"] = True
                options["description"] = previous_coffin_text(product)
            else:
                options.pop("description", None)
                options.pop("crematorium", None)
            product.options = options
            product.save(update_fields=["options"])
    for name in NAME_TEXT:
        for product in Product.objects.filter(name=name, sku=""):
            options = dict(product.options or {})
            options.pop("description", None)
            product.options = options
            product.save(update_fields=["options"])


class Migration(migrations.Migration):
    dependencies = [
        ("crm", "0070_lacquered_standard_descriptions"),
    ]

    operations = [
        migrations.RunPython(apply_supplier_descriptions, restore_previous_descriptions),
    ]
