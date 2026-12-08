from django.core.management.base import BaseCommand

from crm.cemetery_import import import_cemeteries


class Command(BaseCommand):
    help = "Заменяет список мест погребения на список из файла: только название и адрес."

    def handle(self, *args, **options):
        result = import_cemeteries()
        self.stdout.write(f"добавлено: {result['added']}")
        self.stdout.write(f"уже были: {result['kept']}")
        self.stdout.write(f"убрано: {result['removed']}")
        self.stdout.write(f"оставлено в заказах: {result['kept_on_orders']}")
        self.stdout.write("взяты только название и адрес")
