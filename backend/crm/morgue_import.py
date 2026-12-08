import json
from pathlib import Path

DATA_PATH = Path(__file__).resolve().parent / "data" / "morgues.json"


def morgue_rows():
    rows = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    if not isinstance(rows, list):
        raise ValueError("Список моргов не прочитан.")
    cleaned = []
    seen = set()
    for row in rows:
        name = str(row.get("name") or "").strip()
        address = str(row.get("address") or "").strip()
        if not name or name in seen:
            continue
        seen.add(name)
        cleaned.append({"name": name, "address": address})
    return cleaned


def replace_morgue_list(Place, Order, Appeal, Assignment, rows=None):
    wanted = rows if rows is not None else morgue_rows()
    names = {row["name"] for row in wanted}
    added = 0
    kept = 0
    removed = 0
    kept_on_orders = 0
    for place in list(Place.objects.filter(is_morgue=True, is_test=False)):
        if place.name in names and place.address == next(row["address"] for row in wanted if row["name"] == place.name):
            kept += 1
            continue
        used = (
            Order.objects.filter(morgue=place).exists()
            or Order.objects.filter(planned_place=place).exists()
            or Appeal.objects.filter(morgue=place).exists()
            or Assignment.objects.filter(place=place).exists()
        )
        if used:
            place.is_morgue = False
            place.save(update_fields=["is_morgue", "updated_at"])
            kept_on_orders += 1
        else:
            place.delete()
            removed += 1
    for row in wanted:
        if Place.objects.filter(name=row["name"], address=row["address"], is_morgue=True, is_test=False).exists():
            continue
        Place.objects.create(name=row["name"], address=row["address"], is_morgue=True, is_test=False)
        added += 1
    return {"added": added, "kept": kept, "removed": removed, "kept_on_orders": kept_on_orders}


def import_morgues(rows=None):
    from crm.models import Appeal, Assignment, Order, Place

    return replace_morgue_list(Place, Order, Appeal, Assignment, rows)
