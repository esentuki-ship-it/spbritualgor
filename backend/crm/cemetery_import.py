import json
from pathlib import Path

DATA_PATH = Path(__file__).resolve().parent / "data" / "cemeteries.json"


def cemetery_rows():
    rows = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    if not isinstance(rows, list):
        raise ValueError("Список мест погребения не прочитан.")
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


def replace_cemetery_list(Place, Order, Appeal, Assignment, rows=None):
    wanted = rows if rows is not None else cemetery_rows()
    added = 0
    kept = 0
    removed = 0
    kept_on_orders = 0
    for place in list(Place.objects.filter(is_cemetery=True, is_test=False)):
        match = next((row for row in wanted if row["name"] == place.name and row["address"] == place.address), None)
        if match is not None:
            kept += 1
            continue
        used = (
            Order.objects.filter(burial_place=place).exists()
            or Order.objects.filter(morgue=place).exists()
            or Order.objects.filter(planned_place=place).exists()
            or Appeal.objects.filter(burial_place=place).exists()
            or Appeal.objects.filter(morgue=place).exists()
            or Assignment.objects.filter(place=place).exists()
        )
        if used:
            place.is_cemetery = False
            place.save(update_fields=["is_cemetery", "updated_at"])
            kept_on_orders += 1
        else:
            place.delete()
            removed += 1
    for row in wanted:
        if Place.objects.filter(name=row["name"], address=row["address"], is_cemetery=True, is_test=False).exists():
            continue
        Place.objects.create(
            name=row["name"],
            address=row["address"],
            is_morgue=False,
            is_cemetery=True,
            is_test=False,
        )
        added += 1
    return {"added": added, "kept": kept, "removed": removed, "kept_on_orders": kept_on_orders}


def import_cemeteries(rows=None):
    from crm.models import Appeal, Assignment, Order, Place

    return replace_cemetery_list(Place, Order, Appeal, Assignment, rows)
