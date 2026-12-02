import json
import shutil
from decimal import Decimal, InvalidOperation
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from crm.models import CatalogGroup, Product


class Command(BaseCommand):
    help = "Импортирует товары из папки с products.json и фото в категорию каталога."

    def add_arguments(self, parser):
        parser.add_argument("path", help="Папка с products.json и фотографиями")

    def handle(self, *args, **options):
        root = Path(options["path"])
        if not root.is_dir():
            raise CommandError(f"Путь недоступен: {root}")
        spec_path = root / "products.json"
        if not spec_path.is_file():
            raise CommandError(f"В папке нет products.json: {root}")
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
        group_name = str(spec.get("subsection") or "").strip()
        if not group_name:
            raise CommandError("В products.json нет названия категории.")
        group = CatalogGroup.objects.filter(name=group_name, section__name="Гробы").select_related("section").first()
        if group is None:
            raise CommandError(f"В каталоге нет категории «{group_name}».")
        rows = spec.get("products")
        if not isinstance(rows, list):
            raise CommandError("В products.json нет списка products.")

        slug = str((rows[0].get("category") or {}).get("slug") or "catalog").strip() if rows else "catalog"
        public_dir = settings.BASE_DIR.parent / "frontend" / "public" / "catalog" / slug
        public_dir.mkdir(parents=True, exist_ok=True)

        added = 0
        updated = 0
        skipped = []
        missing_unit = 0
        seen = set()

        for index, row in enumerate(rows, start=1):
            sku = str(row.get("sku") or "").strip()
            name = str(row.get("name") or "").strip()
            raw_price = row.get("price")
            image_rel = str(row.get("image") or "").strip()
            currency = str(row.get("currency") or "").strip()
            label = sku or f"строка {index}"
            if not sku:
                skipped.append(f"{label}: нет артикула")
                continue
            if sku in seen:
                skipped.append(f"{sku}: артикул повторяется в файле")
                continue
            seen.add(sku)
            if not name:
                skipped.append(f"{sku}: нет названия")
                continue
            if raw_price in (None, ""):
                skipped.append(f"{sku}: нет цены")
                continue
            try:
                price = Decimal(str(raw_price))
            except InvalidOperation:
                skipped.append(f"{sku}: цена не число")
                continue
            if price < 0:
                skipped.append(f"{sku}: цена отрицательная")
                continue
            if currency and currency != "RUB":
                skipped.append(f"{sku}: валюта {currency}, в каталоге цена хранится в рублях")
                continue
            category_name = str((row.get("category") or {}).get("name") or group_name).strip()
            if category_name != group.name:
                skipped.append(f"{sku}: категория «{category_name}» не совпадает с «{group.name}»")
                continue
            if not str(row.get("unit") or "").strip():
                missing_unit += 1
            if not image_rel:
                skipped.append(f"{sku}: нет фото")
                continue
            source = (root / image_rel).resolve()
            if not source.is_file() or not str(source).startswith(str(root.resolve())):
                skipped.append(f"{sku}: файл фото не найден ({image_rel})")
                continue
            filename = source.name
            shutil.copyfile(source, public_dir / filename)
            image = f"/catalog/{slug}/{filename}"
            with transaction.atomic():
                product = Product.objects.filter(sku=sku).first()
                if product is None:
                    Product.objects.create(
                        sku=sku,
                        name=name,
                        default_price=price,
                        image=image,
                        section=group.section,
                        group=group,
                        is_test=False,
                    )
                    added += 1
                    continue
                changed = False
                if product.name != name:
                    product.name = name
                    changed = True
                if product.default_price != price:
                    product.default_price = price
                    changed = True
                if product.image != image:
                    product.image = image
                    changed = True
                if product.section_id != group.section_id:
                    product.section = group.section
                    changed = True
                if product.group_id != group.id:
                    product.group = group
                    changed = True
                if product.is_test:
                    product.is_test = False
                    changed = True
                if changed:
                    product.save()
                    updated += 1
                else:
                    skipped.append(f"{sku}: уже совпадает с каталогом")

        self.stdout.write(f"добавлено: {added}")
        self.stdout.write(f"обновлено: {updated}")
        self.stdout.write(f"пропущено: {len(skipped)}")
        for line in skipped:
            self.stdout.write(f"пропуск: {line}")
        if missing_unit:
            self.stdout.write(f"не заполнено: единица — в файле нет у {missing_unit} позиций")
        self.stdout.write("валюта: отдельного поля нет, цена записана в рублях")
