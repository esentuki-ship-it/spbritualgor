import json
from pathlib import Path

from crm.models import Place

DATA_PATH = Path(__file__).resolve().parent / "data" / "morgues.json"


def morgue_rows():
    rows = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    if not isinstance(rows, list):
        raise ValueError("Список моргов не прочитан.")
    cleaned = []
    for row in rows:
        name = str(row.get("name") or "").strip()
        address = str(row.get("address") or "").strip()
        if not name or not address:
            continue
        cleaned.append({"name": name, "address": address})
    return cleaned


def import_morgues(rows=None):
    added = 0
    skipped = 0
    for row in rows if rows is not None else morgue_rows():
        name = row["name"]
        address = row["address"]
        place = Place.objects.filter(name=name, address=address, is_morgue=True).first()
        if place is None:
            Place.objects.create(name=name, address=address, is_morgue=True, is_test=False)
            added += 1
        else:
            skipped += 1
    return added, skipped
