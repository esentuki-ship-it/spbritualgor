from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from crm.models import (
    Appeal,
    AppealSource,
    Assignment,
    AutomationSetting,
    Contact,
    Contractor,
    Crew,
    Deceased,
    Document,
    Order,
    OrderContact,
    OrderLine,
    Payment,
    Place,
    Product,
    ServiceDirection,
    StaffProfile,
    StaffRole,
    StaffTask,
    Vehicle,
)
from crm.services import create_processing_task, log_change, next_number

User = get_user_model()


def at_hour(days, hour, minute=0):
    moment = timezone.localtime() + timedelta(days=days)
    return moment.replace(hour=hour, minute=minute, second=0, microsecond=0)


class Command(BaseCommand):
    help = "Создаёт демонстрационные записи с пометкой ТЕСТ."

    def handle(self, *args, **options):
        from crm.cemetery_import import import_cemeteries
        from crm.morgue_import import import_morgues

        result = import_morgues()
        self.stdout.write(f"морги: добавлено {result['added']}, уже были {result['kept']}")
        cemeteries = import_cemeteries()
        self.stdout.write(f"места погребения: добавлено {cemeteries['added']}, уже были {cemeteries['kept']}")
        if User.objects.filter(username="demo").exists():
            self.stdout.write("Демо-данные уже есть, повторно не создаю.")
            return
        with transaction.atomic():
            self.seed()
        self.stdout.write(self.style.SUCCESS("Демо-кабинет заполнен тестовыми записями."))

    def seed(self):
        settings = [
            ("appeal_processing_hours", "Срок задачи на обработку нового обращения, часы"),
            ("callback_hours", "Срок задачи на обратный звонок, часы"),
            ("overdue_notice_hours", "Интервал предупреждения о сроке задачи, часы"),
        ]
        for code, title in settings:
            AutomationSetting.objects.get_or_create(code=code, defaults={"title": title, "hours": None})

        demo = self.person("demo", "ТЕСТ", "Сотрудник", StaffRole.Code.DIRECTOR)
        dispatcher = self.person("dispatcher", "ТЕСТ", "Диспетчер", StaffRole.Code.DISPATCHER)
        agent_one = self.person("agent-one", "ТЕСТ", "Агент Один", StaffRole.Code.AGENT)
        agent_two = self.person("agent-two", "ТЕСТ", "Агент Два", StaffRole.Code.AGENT)
        logistician = self.person(
            "logistician", "ТЕСТ", "Администратор-логист", StaffRole.Code.ADMIN_LOGISTICIAN
        )

        source = AppealSource.objects.create(name="ТЕСТ. Источник не утверждён", is_test=True)
        AppealSource.objects.get_or_create(name="ТЕСТ Сайт 1", defaults={"is_test": True})
        AppealSource.objects.get_or_create(name="ТЕСТ Сайт 2", defaults={"is_test": True})
        direction = ServiceDirection.objects.create(name="ТЕСТ. Направление не утверждено", is_test=True)
        place = Place.objects.create(name="ТЕСТ. Адрес не задан", address="ТЕСТ", is_test=True)
        Place.objects.get_or_create(name="ТЕСТ Морг 1", defaults={"address": "ТЕСТ", "is_morgue": True, "is_test": True})
        Place.objects.get_or_create(name="ТЕСТ Морг 2", defaults={"address": "ТЕСТ", "is_morgue": True, "is_test": True})
        vehicle = Vehicle.objects.create(name="ТЕСТ. Автомобиль 1", plate="Т000ТТ 00", is_test=True)
        crew = Crew.objects.create(name="ТЕСТ. Бригада 1", is_test=True)
        contractor = Contractor.objects.create(name="ТЕСТ. Подрядчик", phone="+7 000 000-00-09", is_test=True)
        for code, name in (
            ("favorit", "ТЕСТ Фаворит"),
            ("transport_1", "ТЕСТ Транспортная компания 1"),
            ("transport_2", "ТЕСТ Транспортная компания 2"),
        ):
            Contractor.objects.get_or_create(code=code, defaults={"name": name, "is_test": True})
        service = Product.objects.create(name="ТЕСТ. Услуга", unit="услуга", is_test=True)
        Product.objects.get_or_create(name="ТЕСТ Катафалк", defaults={"unit": "услуга", "default_price": None, "is_test": True})
        goods = Product.objects.create(
            name="ТЕСТ. Товар",
            unit="шт.",
            default_price=Decimal("100.00"),
            is_test=True,
        )

        maria = Contact.objects.create(
            full_name="ТЕСТ Мария",
            phone="+7 000 100-00-01",
            extra_contacts="ТЕСТ. Дополнительный контакт не задан",
            is_test=True,
        )
        sergey = Contact.objects.create(
            full_name="ТЕСТ Сергей",
            phone="+7 000 100-00-02",
            is_test=True,
        )
        deceased = Deceased.objects.create(full_name="ТЕСТ ФИО усопшего", is_test=True)

        new_appeal = Appeal.objects.create(
            number=next_number("appeal", "ОБР"),
            channel=Appeal.Channel.CALL,
            source=source,
            phone=maria.phone,
            person_name=maria.full_name,
            summary="ТЕСТ. Первичный звонок, состав не ясен",
            dispatcher=dispatcher,
            status=Appeal.Status.NEW,
            next_step="ТЕСТ. Уточнить запрос",
            is_test=True,
        )
        create_processing_task(new_appeal)

        repeat = Appeal.objects.create(
            number=next_number("appeal", "ОБР"),
            channel=Appeal.Channel.CALL,
            source=source,
            phone=maria.phone,
            person_name="ТЕСТ Мария повторно",
            summary="ТЕСТ. Повторный звонок с тем же телефоном",
            dispatcher=dispatcher,
            agent=agent_one,
            status=Appeal.Status.IN_PROGRESS,
            next_step="ТЕСТ. Не объединять со старым контактом без решения сотрудника",
            is_test=True,
        )
        create_processing_task(repeat)

        refused = Appeal.objects.create(
            number=next_number("appeal", "ОБР"),
            channel=Appeal.Channel.SITE,
            source=source,
            phone="+7 000 100-00-03",
            person_name="ТЕСТ Отказ",
            summary="ТЕСТ. Обращение без заказа",
            dispatcher=dispatcher,
            status=Appeal.Status.REFUSED,
            reason="ТЕСТ. Причина отказа",
            is_test=True,
        )
        create_processing_task(refused)

        first_order = Order.objects.create(
            number=next_number("order", "ЗАК"),
            appeal=repeat,
            deceased=deceased,
            agent=agent_one,
            logistician=logistician,
            direction=direction,
            planned_place=place,
            planned_start=at_hour(1, 10),
            planned_end=at_hour(1, 13),
            stage=Order.Stage.CREATED,
            settlement_status=Order.Settlement.OPEN,
            comment="ТЕСТ. Согласованная стоимость ещё не указана",
            is_test=True,
        )
        repeat.status = Appeal.Status.ORDER_CREATED
        repeat.save(update_fields=["status", "updated_at"])
        OrderContact.objects.create(order=first_order, contact=maria, role=OrderContact.Role.CUSTOMER)
        OrderLine.objects.create(
            order=first_order,
            product=service,
            name=service.name,
            quantity=Decimal("1.00"),
            unit=service.unit,
            price=Decimal("0.00"),
        )

        second_order = Order.objects.create(
            number=next_number("order", "ЗАК"),
            agent=agent_two,
            logistician=logistician,
            direction=direction,
            planned_place=place,
            planned_start=at_hour(1, 11),
            planned_end=at_hour(1, 14),
            agreed_cost=Decimal("1500.00"),
            stage=Order.Stage.IN_WORK,
            settlement_status=Order.Settlement.OPEN,
            comment="ТЕСТ. Оплата не переводит этап",
            is_test=True,
        )
        OrderContact.objects.create(order=second_order, contact=sergey, role=OrderContact.Role.CUSTOMER)
        OrderContact.objects.create(order=second_order, contact=maria, role=OrderContact.Role.ADDITIONAL)
        OrderLine.objects.create(
            order=second_order,
            product=goods,
            name=goods.name,
            quantity=Decimal("2.00"),
            unit=goods.unit,
            price=Decimal("100.00"),
            contractor=contractor,
            status=OrderLine.Status.PENDING,
        )
        log_change(
            actor=demo,
            entity_type="order",
            entity_id=second_order.id,
            field="agreed_cost",
            field_label="Согласованная стоимость",
            old_value="",
            new_value="1500.00",
            order=second_order,
        )
        Payment.objects.create(
            order=second_order,
            amount=Decimal("500.00"),
            paid_on=timezone.localdate(),
            method=Payment.Method.TRANSFER,
            confirm_status=Payment.Confirm.RECORDED,
            note="ТЕСТ. Не подтверждена",
            created_by=dispatcher,
        )
        Assignment.objects.create(
            order=first_order,
            work_type="ТЕСТ. Выезд",
            assignee=agent_one,
            crew=crew,
            vehicle=vehicle,
            place=place,
            planned_start=at_hour(1, 10),
            planned_end=at_hour(1, 12),
            status=Assignment.Status.PLANNED,
            comment="ТЕСТ",
        )
        Assignment.objects.create(
            order=second_order,
            work_type="ТЕСТ. Пересекающийся выезд",
            assignee=agent_two,
            vehicle=vehicle,
            place=place,
            planned_start=at_hour(1, 11),
            planned_end=at_hour(1, 13),
            status=Assignment.Status.PLANNED,
            comment="ТЕСТ. Пересечение автомобиля",
            overlap_acknowledged=True,
        )
        Assignment.objects.create(
            order=second_order,
            work_type="ТЕСТ. Пересечение бригады",
            assignee=logistician,
            crew=crew,
            place=place,
            planned_start=at_hour(1, 11, 30),
            planned_end=at_hour(1, 12, 30),
            status=Assignment.Status.PLANNED,
            comment="ТЕСТ. Пересечение бригады",
            overlap_acknowledged=True,
        )
        Document.objects.create(
            order=second_order,
            doc_type="ТЕСТ. Тип документа не утверждён",
            number="Т-1",
            doc_date=timezone.localdate(),
            version=1,
            approval_status=Document.Approval.DRAFT,
            is_test=True,
        )
        StaffTask.objects.create(
            title=f"ТЕСТ. Задача по заказу {second_order.number}",
            kind=StaffTask.Kind.OTHER,
            assignee=agent_two,
            order=second_order,
            status=StaffTask.Status.OPEN,
            is_test=True,
        )

    def person(self, username, last_name, first_name, role):
        user = User.objects.create(username=username, last_name=last_name, first_name=first_name)
        user.set_unusable_password()
        user.save()
        StaffRole.objects.create(user=user, role=role)
        phones = {"agent-one": "+7 000 200-00-11", "agent-two": "+7 000 200-00-12"}
        if username in phones:
            StaffProfile.objects.create(user=user, phone=phones[username])
        return user
