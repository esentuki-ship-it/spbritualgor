from django.core.management.base import BaseCommand

from crm.morgue_import import import_morgues


class Command(BaseCommand):
    help = "Добавляет морги из списка: только название и адрес."

    def handle(self, *args, **options):
        added, skipped = import_morgues()
        self.stdout.write(f"добавлено: {added}")
        self.stdout.write(f"пропущено: {skipped}")
        self.stdout.write("взяты только название и адрес")
