from datetime import datetime, time, timedelta
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

from django.db import IntegrityError, transaction
from django.db.models import Exists, OuterRef, Q
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime
from rest_framework.exceptions import ValidationError

from .models import (
    Appeal,
    Assignment,
    AutomationSetting,
    Contact,
    Contractor,
    Deceased,
    HistoryEntry,
    NumberSequence,
    Order,
    OrderContact,
    OrderLine,
    StaffTask,
)
from .utils import display_user, format_money, format_quantity, intervals_overlap, money


def next_number(code, prefix):
    with transaction.atomic():
        seq = NumberSequence.objects.select_for_update().filter(code=code).first()
        if seq is None:
            try:
                with transaction.atomic():
                    seq = NumberSequence.objects.create(code=code, last_value=0)
            except IntegrityError:
                seq = NumberSequence.objects.select_for_update().get(code=code)
        seq.last_value += 1
        seq.save(update_fields=["last_value"])
        return f"{prefix}-{seq.last_value:05d}"


def log_change(
    *,
    actor,
    entity_type,
    entity_id,
    field,
    field_label,
    old_value,
    new_value,
    appeal=None,
    order=None,
):
    old_text = "" if old_value is None else str(old_value)
    new_text = "" if new_value is None else str(new_value)
    if old_text == new_text:
        return None
    user = actor if getattr(actor, "is_authenticated", False) else None
    return HistoryEntry.objects.create(
        actor=user,
        entity_type=entity_type,
        entity_id=str(entity_id),
        field=field,
        field_label=field_label,
        old_value=old_text,
        new_value=new_text,
        appeal=appeal,
        order=order,
    )


def log_diff(actor, entity_type, entity_id, before, after, labels, appeal=None, order=None):
    for field, label in labels.items():
        log_change(
            actor=actor,
            entity_type=entity_type,
            entity_id=entity_id,
            field=field,
            field_label=label,
            old_value=before.get(field, ""),
            new_value=after.get(field, ""),
            appeal=appeal,
            order=order,
        )


def appeal_snapshot(appeal):
    return {
        "status": appeal.get_status_display(),
        "agent": display_user(appeal.agent),
        "dispatcher": display_user(appeal.dispatcher),
        "reason": appeal.reason,
        "next_step": appeal.next_step,
        "summary": appeal.summary,
        "phone": appeal.phone,
        "person_name": appeal.person_name,
    }


APPEAL_LABELS = {
    "status": "Статус",
    "agent": "Агент",
    "dispatcher": "Диспетчер",
    "reason": "Причина",
    "next_step": "Следующий шаг",
    "summary": "Суть запроса",
    "phone": "Телефон",
    "person_name": "Имя",
}


def format_stamp(value):
    if not value:
        return ""
    local = timezone.localtime(value)
    return local.strftime("%Y-%m-%d %H:%M")


def order_snapshot(order):
    return {
        "stage": order.get_stage_display(),
        "settlement_status": order.get_settlement_status_display(),
        "agreed_cost": format_money(order.agreed_cost),
        "discount_amount": format_money(order.discount_amount),
        "large_order": "да" if order.large_order else "нет",
        "approval_state": order.get_approval_state_display(),
        "cancel_reason": order.cancel_reason,
        "first_contact": order.first_contact,
        "agent": display_user(order.agent),
        "logistician": display_user(order.logistician),
        "comment": order.comment,
        "direction": order.direction.name if order.direction_id else "",
        "deceased": order.deceased.full_name if order.deceased_id else "",
        "morgue": order.morgue.name if order.morgue_id else "",
        "burial_place": order.burial_place.name if order.burial_place_id else "",
        "belongings_delivery_at": format_stamp(order.belongings_delivery_at),
        "farewell_departure_at": format_stamp(order.farewell_departure_at),
        "planned_start": format_stamp(order.planned_start),
        "planned_end": format_stamp(order.planned_end),
        "actual_start": format_stamp(order.actual_start),
        "actual_end": format_stamp(order.actual_end),
    }


ORDER_LABELS = {
    "stage": "Этап",
    "settlement_status": "Статус расчётов",
    "pay_coverage": "Тип оплаты",
    "agreed_cost": "Согласованная стоимость",
    "discount_amount": "Сумма скидки",
    "large_order": "Крупный заказ",
    "approval_state": "Утверждение",
    "cancel_reason": "Причина отмены",
    "first_contact": "Первое общение",
    "agent": "Агент",
    "logistician": "Администратор-логист",
    "comment": "Комментарий",
    "direction": "Направление услуги",
    "deceased": "Усопший",
    "morgue": "Морг",
    "burial_place": "Место погребения",
    "belongings_delivery_at": "Доставка принадлежностей",
    "farewell_departure_at": "Отъезд на прощание",
    "planned_start": "Плановое начало",
    "planned_end": "Плановое окончание",
    "actual_start": "Фактическое начало",
    "actual_end": "Фактическое окончание",
}


def line_snapshot(line):
    return {
        "name": line.name,
        "quantity": format_quantity(line.quantity),
        "price": format_money(line.price),
        "status": line.get_status_display(),
        "contractor": line.contractor.name if line.contractor_id else "",
    }


LINE_LABELS = {
    "name": "Наименование",
    "quantity": "Количество",
    "price": "Цена",
    "status": "Статус позиции",
    "contractor": "Исполнитель",
}


def find_phone_matches(phone_normalized, exclude_appeal_id=None, exclude_contact_id=None, limit=8):
    if not phone_normalized or len(phone_normalized) < 6:
        return {"appeals": [], "contacts": [], "orders": []}
    appeals = Appeal.objects.filter(phone_normalized=phone_normalized).order_by("-created_at")
    if exclude_appeal_id:
        appeals = appeals.exclude(pk=exclude_appeal_id)
    contacts = Contact.objects.filter(phone_normalized=phone_normalized).order_by("-created_at")
    if exclude_contact_id:
        contacts = contacts.exclude(pk=exclude_contact_id)
    orders = (
        Order.objects.filter(deleted_at__isnull=True)
        .filter(Q(appeal__phone_normalized=phone_normalized) | Q(order_contacts__contact__phone_normalized=phone_normalized))
        .distinct()
        .order_by("-created_at")
    )
    return {
        "appeals": [
            {
                "id": item.id,
                "number": item.number,
                "person_name": item.person_name,
                "phone": item.phone,
                "status": item.status,
                "status_label": item.get_status_display(),
                "created_at": item.created_at.isoformat(),
            }
            for item in appeals[:limit]
        ],
        "contacts": [
            {
                "id": item.id,
                "full_name": item.full_name,
                "phone": item.phone,
            }
            for item in contacts[:limit]
        ],
        "orders": [
            {
                "id": item.id,
                "number": item.number,
                "stage": item.stage,
                "stage_label": order_stage_label(item),
                "created_at": item.created_at.isoformat(),
            }
            for item in orders[:limit]
        ],
    }


def conflict_payload(row, resource):
    if resource == "vehicle":
        resource_name = row.vehicle.name if row.vehicle_id else ""
        resource_label = "Транспорт"
    else:
        resource_name = row.crew.name if row.crew_id else ""
        resource_label = "Бригада"
    return {
        "assignment_id": row.id,
        "order_id": row.order_id,
        "order_number": row.order.number,
        "resource": resource,
        "resource_label": resource_label,
        "resource_name": resource_name,
        "planned_start": row.planned_start.isoformat() if row.planned_start else None,
        "planned_end": row.planned_end.isoformat() if row.planned_end else None,
    }


def find_overlaps(vehicle_id, crew_id, start, end, exclude_id=None):
    if not vehicle_id and not crew_id:
        return []
    if not start or not end or end <= start:
        return []
    queryset = (
        Assignment.objects.filter(order__deleted_at__isnull=True)
        .exclude(status=Assignment.Status.CANCELLED)
        .filter(
            planned_start__isnull=False,
            planned_end__isnull=False,
            planned_start__lt=end,
            planned_end__gt=start,
        )
        .select_related("order", "vehicle", "crew")
    )
    if exclude_id:
        queryset = queryset.exclude(pk=exclude_id)
    conflicts = []
    if vehicle_id:
        for row in queryset.filter(vehicle_id=vehicle_id):
            conflicts.append(conflict_payload(row, "vehicle"))
    if crew_id:
        for row in queryset.filter(crew_id=crew_id):
            conflicts.append(conflict_payload(row, "crew"))
    return conflicts


def count_conflicting_assignments():
    rows = list(
        Assignment.objects.filter(order__deleted_at__isnull=True)
        .exclude(status=Assignment.Status.CANCELLED)
        .exclude(planned_start=None)
        .exclude(planned_end=None)
        .only("id", "vehicle_id", "crew_id", "planned_start", "planned_end", "status")
    )
    conflicted = set()
    for index, row in enumerate(rows):
        for other in rows[index + 1 :]:
            if not intervals_overlap(row.planned_start, row.planned_end, other.planned_start, other.planned_end):
                continue
            same_vehicle = row.vehicle_id and row.vehicle_id == other.vehicle_id
            same_crew = row.crew_id and row.crew_id == other.crew_id
            if same_vehicle or same_crew:
                conflicted.add(row.id)
                conflicted.add(other.id)
    return len(conflicted)


def sync_approval(order, discount_before, large_before):
    from decimal import Decimal

    needs = (order.discount_amount or Decimal("0")) > 0 or bool(order.large_order)
    changed = order.discount_amount != discount_before or bool(order.large_order) != bool(large_before)
    if not needs:
        order.approval_state = Order.Approval.NONE
        order.approval_note = ""
        order.approved_by = None
        order.approved_at = None
    elif changed:
        order.approval_state = Order.Approval.PENDING
        order.approved_by = None
        order.approved_at = None
    order.save(
        update_fields=[
            "approval_state",
            "approval_note",
            "approved_by",
            "approved_at",
            "updated_at",
        ]
    )


def refresh_settlement(order, actor=None):
    from decimal import Decimal

    total = sum((line.amount for line in order.lines.all()), Decimal("0"))
    paid = sum(
        (
            payment.amount
            for payment in order.payments.all()
            if not payment.awaiting_provider
        ),
        Decimal("0"),
    )
    if total <= 0 or paid <= 0:
        status = Order.Settlement.OPEN
    elif paid < total:
        status = Order.Settlement.PARTIAL
    else:
        status = Order.Settlement.SETTLED
    changed = order.settlement_status != status
    if changed:
        old = order.get_settlement_status_display()
        order.settlement_status = status
        order.save(update_fields=["settlement_status", "updated_at"])
        log_change(
            actor=actor,
            entity_type="order",
            entity_id=order.id,
            field="settlement_status",
            field_label="Оплата заказа",
            old_value=old,
            new_value=order.get_settlement_status_display(),
            appeal=order.appeal,
            order=order,
        )
    advance_paid_stage(order, actor)


def mark_order_paid(order, actor):
    from decimal import Decimal

    from .models import Payment

    total = sum((line.amount for line in order.lines.all()), Decimal("0"))
    paid = sum(
        (payment.amount for payment in order.payments.all() if not payment.awaiting_provider),
        Decimal("0"),
    )
    remainder = total - paid
    if order.settlement_status == Order.Settlement.SETTLED and remainder <= 0:
        return order
    if remainder > 0:
        methods = {
            Order.PayWhen.CASH: Payment.Method.CASH,
            Order.PayWhen.CARD: Payment.Method.CARD,
            Order.PayWhen.ONLINE: Payment.Method.LINK,
            Order.PayWhen.SBP: Payment.Method.TRANSFER,
        }
        Payment.objects.create(
            order=order,
            amount=remainder,
            paid_on=timezone.localdate(),
            method=methods.get(order.pay_when, Payment.Method.OTHER),
            confirm_status=Payment.Confirm.CONFIRMED,
            note="Директор отметил: оплачено",
            reconciled=True,
            reconciled_at=timezone.now(),
            reconciled_by=actor,
            created_by=actor,
            confirmed_by=actor,
        )
        refresh_settlement(order, actor=actor)
    else:
        old = order.get_settlement_status_display()
        order.settlement_status = Order.Settlement.SETTLED
        order.save(update_fields=["settlement_status", "updated_at"])
        log_change(
            actor=actor,
            entity_type="order",
            entity_id=order.id,
            field="settlement_status",
            field_label="Оплата заказа",
            old_value=old,
            new_value=order.get_settlement_status_display(),
            appeal=order.appeal,
            order=order,
        )
    order.refresh_from_db()
    notify(order.agent, order, f"{order.number}: заказ оплачен.")
    return order


def withhold_customer_phone(actor, *, appeal=None, order=None):
    from .access import can_reassign_agent

    agent_id = None
    if appeal is not None and appeal.agent_id:
        agent_id = appeal.agent_id
    elif order is not None and order.agent_id:
        agent_id = order.agent_id
    if not agent_id or agent_id == getattr(actor, "id", None):
        if appeal is not None and appeal.phone_withheld and order is not None and not order.phone_withheld:
            order.phone_withheld = True
            order.save(update_fields=["phone_withheld", "updated_at"])
        return
    if not can_reassign_agent(actor):
        return
    if appeal is not None and not appeal.phone_withheld:
        appeal.phone_withheld = True
        appeal.save(update_fields=["phone_withheld", "updated_at"])
    if appeal is not None:
        Order.objects.filter(appeal=appeal, deleted_at__isnull=True).update(phone_withheld=True)
    if order is not None:
        if not order.phone_withheld:
            order.phone_withheld = True
            order.save(update_fields=["phone_withheld", "updated_at"])
        if order.appeal_id:
            linked = order.appeal
            if linked is not None and not linked.phone_withheld:
                linked.phone_withheld = True
                linked.save(update_fields=["phone_withheld", "updated_at"])


def mark_will_call(actor, *, appeal=None, order=None):
    from rest_framework.exceptions import PermissionDenied

    target = appeal or order
    if target is None or target.agent_id != actor.id:
        raise PermissionDenied("«Позвонит» нажимает агент, которому передали заявку.")
    withheld = False
    if appeal is not None and appeal.phone_withheld:
        withheld = True
    if order is not None and (order.phone_withheld or (order.appeal_id and order.appeal.phone_withheld)):
        withheld = True
    if not withheld:
        raise ValidationError("Кнопка «Позвонит» доступна, когда диспетчер передал заявку и скрыл номер.")
    moment = timezone.now()
    if appeal is not None:
        appeal.will_call_at = moment
        appeal.save(update_fields=["will_call_at", "updated_at"])
        Order.objects.filter(appeal=appeal, deleted_at__isnull=True).update(will_call_at=moment)
        notice_order = appeal.orders.filter(deleted_at__isnull=True).order_by("-id").first()
        text = f"{appeal.number}: агент позвонит. Номер остаётся у диспетчера."
        if appeal.dispatcher_id:
            notify(appeal.dispatcher, notice_order, text)
        else:
            notify_dispatchers(notice_order, text)
        return appeal
    order.will_call_at = moment
    order.save(update_fields=["will_call_at", "updated_at"])
    text = f"{order.number}: агент позвонит. Номер остаётся у диспетчера."
    notify_dispatchers(order, text)
    return order


def notify_dispatchers(order, text):
    from django.contrib.auth import get_user_model

    from .models import StaffRole

    users = get_user_model().objects.filter(staff_roles__role=StaffRole.Code.DISPATCHER).distinct()
    for user in users:
        notify(user, order, text)


def notify(user, order, text):
    from .models import Notification

    if user is None:
        return
    Notification.objects.create(user=user, order=order, text=text[:300])


def notify_directors(order, text):
    from django.contrib.auth import get_user_model

    from .models import StaffRole

    users = get_user_model().objects.filter(
        staff_roles__role__in=[StaffRole.Code.DIRECTOR, StaffRole.Code.SUPERADMIN]
    ).distinct()
    for user in users:
        notify(user, order, text)


def due_from_setting(code):
    hours = AutomationSetting.objects.filter(code=code).values_list("hours", flat=True).first()
    if not hours:
        return None
    return timezone.now() + timedelta(hours=hours)


def create_processing_task(appeal):
    StaffTask.objects.create(
        title=f"Обработать обращение {appeal.number}",
        kind=StaffTask.Kind.PROCESS,
        assignee=appeal.dispatcher,
        appeal=appeal,
        due_at=due_from_setting("appeal_processing_hours"),
        is_test=appeal.is_test,
    )


CALLBACK_MINUTES = 10


def create_callback_task(appeal, actor=None):
    due = timezone.now() + timedelta(minutes=CALLBACK_MINUTES)
    assignee = appeal.dispatcher or appeal.agent
    if assignee is None and getattr(actor, "is_authenticated", False):
        assignee = actor
    StaffTask.objects.create(
        title=f"Перезвонить по {appeal.number}",
        kind=StaffTask.Kind.CALLBACK,
        assignee=assignee,
        appeal=appeal,
        due_at=due,
        is_test=appeal.is_test,
    )
    appeal.task_due = due
    appeal.save(update_fields=["task_due", "updated_at"])


def funnel_for_source(source):
    from .models import Funnel

    if source is not None:
        scoped = Funnel.objects.filter(source=source).first()
        if scoped is not None:
            return scoped
    return Funnel.objects.filter(is_default=True).order_by("id").first()


def create_deal_for_appeal(appeal, actor, contact=None, company=None):
    from .models import Deal, Funnel

    existing = Deal.objects.filter(appeal=appeal).first()
    if existing is not None:
        return existing
    funnel = funnel_for_source(appeal.source)
    if funnel is None:
        funnel = Funnel.objects.create(name="Общая", is_default=True)
    stage = Deal.Stage.HANDED if appeal.agent_id else Deal.Stage.NEW
    if contact is not None and company is None:
        company = contact.company
    user = actor if getattr(actor, "is_authenticated", False) else None
    title = (appeal.person_name or appeal.phone or appeal.summary or appeal.number)[:300]
    return Deal.objects.create(
        number=next_number("deal", "СДЕЛ"),
        funnel=funnel,
        title=title,
        contact=contact,
        company=company,
        source=appeal.source,
        appeal=appeal,
        agent=appeal.agent,
        stage=stage,
        is_test=appeal.is_test,
        created_by=user,
    )


def open_lead(appeal, actor, contact=None, company=None):
    create_processing_task(appeal)
    create_callback_task(appeal, actor)
    return create_deal_for_appeal(appeal, actor, contact=contact, company=company)


def sync_deal_with_appeal_agent(appeal):
    from .models import Deal

    if appeal.agent_id is None:
        return
    deal = Deal.objects.filter(appeal=appeal).first()
    if deal is None:
        return
    changed = []
    if deal.agent_id != appeal.agent_id:
        deal.agent = appeal.agent
        changed.append("agent")
    if deal.stage in {Deal.Stage.NEW, Deal.Stage.CONTACT_MADE}:
        deal.stage = Deal.Stage.HANDED
        changed.append("stage")
    if changed:
        changed.append("updated_at")
        deal.save(update_fields=changed)


def notify_dispatchers_text(text):
    from django.contrib.auth import get_user_model

    from .models import StaffRole

    users = get_user_model().objects.filter(staff_roles__role=StaffRole.Code.DISPATCHER).distinct()
    for user in users:
        notify(user, None, text)


MESSENGER_LABELS = {
    "": "Форма",
    "site": "Чат сайта",
    "max": "MAX",
    "telegram": "Telegram",
}


def submit_feedback(*, person_name, phone, body, reply_by, place="form"):
    import secrets

    from .models import Appeal, ClientMessage

    name = str(person_name or "").strip()[:300]
    number = str(phone or "").strip()[:64]
    text = str(body or "").strip()[:4000]
    choice = str(reply_by or "").strip()
    if place == "chat":
        choice = "message"
    if not name:
        raise ValidationError({"person_name": "Укажите, как к вам обращаться."})
    if not number:
        raise ValidationError({"phone": "Укажите телефон."})
    if not text:
        raise ValidationError({"body": "Напишите, что нужно."})
    if choice not in {"call", "message"}:
        raise ValidationError({"reply_by": "Выберите звонок или сообщение."})
    site_chat = place == "chat"
    source = source_named("Чат сайта" if site_chat else "Форма на сайте")
    channel = Appeal.Channel.CALL if choice == "call" else Appeal.Channel.SITE
    appeal = Appeal.objects.create(
        number=next_number("appeal", "ОБР"),
        channel=channel,
        source=source,
        phone=number,
        person_name=name,
        summary=text,
        messenger="site" if site_chat else "",
        reply_token=secrets.token_urlsafe(18),
    )
    mark_repeat(appeal)
    ClientMessage.objects.create(appeal=appeal, direction=ClientMessage.Direction.IN, body=text)
    create_processing_task(appeal)
    if choice == "call":
        create_callback_task(appeal)
    create_deal_for_appeal(appeal, None)
    kind = "просит звонок" if choice == "call" else "написал в чат сайта" if site_chat else "написал в форму"
    notify_dispatchers_text(f"{appeal.number}: {name} {kind}.")
    return appeal


def add_client_message(appeal, body, *, author=None):
    from .models import ClientMessage

    text = str(body or "").strip()[:4000]
    if not text:
        raise ValidationError({"text": "Напишите сообщение."})
    direction = ClientMessage.Direction.OUT if author is not None else ClientMessage.Direction.IN
    delivered = True
    note = ""
    if author is not None and appeal.messenger in {"telegram", "max"}:
        delivered, note = push_messenger_reply(appeal, text)
    message = ClientMessage.objects.create(
        appeal=appeal,
        direction=direction,
        body=text,
        author=author,
        delivered=delivered,
        delivery_note=note,
    )
    Appeal = appeal.__class__
    Appeal.objects.filter(pk=appeal.pk).update(updated_at=timezone.now())
    if author is None:
        notify_dispatchers_text(f"{appeal.number}: новое сообщение от {appeal.person_name or 'клиента'}.")
    return message


def feedback_payload(appeal, *, staff=False):
    from .models import Appeal

    choice = "call" if appeal.channel == Appeal.Channel.CALL else "message"
    messenger = appeal.messenger or ""
    payload = {
        "number": appeal.number,
        "token": appeal.reply_token,
        "person_name": appeal.person_name,
        "reply_by": choice,
        "reply_label": "Перезвоните" if choice == "call" else "Напишите в сообщения",
        "messenger": messenger or "form",
        "messenger_label": MESSENGER_LABELS.get(messenger, "Форма"),
        "status_label": appeal.get_status_display(),
        "messages": [
            {
                "id": row.id,
                "direction": row.direction,
                "direction_label": row.get_direction_display(),
                "body": row.body,
                "created_at": row.created_at,
                **(
                    {"delivered": row.delivered, "delivery_note": row.delivery_note}
                    if staff
                    else {}
                ),
            }
            for row in appeal.client_messages.order_by("id")
        ],
    }
    return payload


def _post_json(url, payload, headers):
    import json
    from urllib.error import HTTPError, URLError
    from urllib.request import Request, urlopen

    data = json.dumps(payload).encode()
    request = Request(url, data=data, headers={"Content-Type": "application/json", **headers}, method="POST")
    try:
        with urlopen(request, timeout=8) as response:
            return response.status, response.read().decode("utf-8", "replace")[:300]
    except HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", "replace")[:300]
    except URLError as exc:
        return 0, str(exc.reason)[:300]


def push_messenger_reply(appeal, text):
    from django.conf import settings

    if appeal.messenger == "telegram":
        token = (settings.TELEGRAM_BOT_TOKEN or "").strip()
        if not token or not appeal.external_chat_id:
            return False, "В Telegram не ушло: бот не подключён."
        status, body = _post_json(
            f"https://api.telegram.org/bot{token}/sendMessage",
            {"chat_id": appeal.external_chat_id, "text": text},
            {},
        )
        if status != 200:
            return False, f"Telegram не принял ответ. {body}"[:300]
        return True, ""
    if appeal.messenger == "max":
        token = (settings.MAX_BOT_TOKEN or "").strip()
        if not token:
            return False, "В MAX не ушло: бот не подключён."
        if appeal.external_chat_type in {"chat", "channel"} and appeal.external_chat_id:
            query = f"chat_id={appeal.external_chat_id}"
        elif appeal.external_user_id:
            query = f"user_id={appeal.external_user_id}"
        else:
            return False, "В MAX не ушло: нет адресата."
        status, body = _post_json(
            f"https://platform-api2.max.ru/messages?{query}",
            {"text": text},
            {"Authorization": token},
        )
        if status != 200:
            return False, f"MAX не принял ответ. {body}"[:300]
        return True, ""
    return True, ""


def _remember_incoming(*, messenger, external_chat_id, external_user_id, external_chat_type, person_name, text, external_id):
    import secrets

    from .models import Appeal, ClientMessage

    if external_id and ClientMessage.objects.filter(external_id=external_id).exists():
        return ClientMessage.objects.select_related("appeal").get(external_id=external_id).appeal
    appeal = Appeal.all_objects.filter(messenger=messenger, external_chat_id=external_chat_id).order_by("-id").first()
    if appeal is None:
        label = MESSENGER_LABELS.get(messenger, messenger)
        appeal = Appeal.objects.create(
            number=next_number("appeal", "ОБР"),
            channel=Appeal.Channel.SITE,
            source=source_named(label),
            person_name=(person_name or label)[:300],
            summary=text[:4000],
            messenger=messenger,
            external_chat_id=external_chat_id[:64],
            external_user_id=(external_user_id or "")[:64],
            external_chat_type=(external_chat_type or "")[:16],
            reply_token=secrets.token_urlsafe(18),
        )
        create_processing_task(appeal)
        create_deal_for_appeal(appeal, None)
    elif external_user_id and appeal.external_user_id != external_user_id:
        appeal.external_user_id = external_user_id[:64]
        appeal.save(update_fields=["external_user_id", "updated_at"])
    ClientMessage.objects.create(
        appeal=appeal,
        direction=ClientMessage.Direction.IN,
        body=text[:4000],
        external_id=external_id or None,
    )
    Appeal.objects.filter(pk=appeal.pk).update(updated_at=timezone.now())
    notify_dispatchers_text(f"{appeal.number}: {MESSENGER_LABELS.get(messenger, messenger)}, {appeal.person_name}.")
    return appeal


def accept_telegram_update(payload):
    if not isinstance(payload, dict):
        return None
    message = payload.get("message") or payload.get("edited_message")
    if not isinstance(message, dict):
        return None
    sender = message.get("from") or {}
    if sender.get("is_bot"):
        return None
    chat = message.get("chat") or {}
    chat_id = chat.get("id")
    text = str(message.get("text") or message.get("caption") or "").strip()
    if chat_id in (None, "") or not text:
        return None
    name = " ".join(part for part in (sender.get("first_name"), sender.get("last_name")) if part).strip()
    if not name:
        name = str(sender.get("username") or chat.get("title") or "Telegram")
    message_id = message.get("message_id")
    external_id = f"telegram:{chat_id}:{message_id}" if message_id not in (None, "") else ""
    return _remember_incoming(
        messenger="telegram",
        external_chat_id=str(chat_id),
        external_user_id=str(sender.get("id") or ""),
        external_chat_type=str(chat.get("type") or ""),
        person_name=name,
        text=text,
        external_id=external_id,
    )


def accept_max_update(payload):
    if not isinstance(payload, dict) or payload.get("update_type") != "message_created":
        return None
    message = payload.get("message")
    if not isinstance(message, dict):
        return None
    sender = message.get("sender") or {}
    if sender.get("is_bot"):
        return None
    recipient = message.get("recipient") or {}
    body = message.get("body") or {}
    text = str(body.get("text") or "").strip()
    user_id = sender.get("user_id")
    chat_id = recipient.get("chat_id")
    chat_type = str(recipient.get("chat_type") or "")
    if not text or (user_id in (None, "") and chat_id in (None, "")):
        return None
    key = str(user_id if chat_type in {"", "dialog"} and user_id not in (None, "") else chat_id)
    name = str(sender.get("name") or "").strip()
    if not name:
        name = " ".join(part for part in (sender.get("first_name"), sender.get("last_name")) if part).strip()
    if not name:
        name = str(sender.get("username") or "MAX")
    mid = body.get("mid")
    external_id = f"max:{mid}" if mid not in (None, "") else ""
    return _remember_incoming(
        messenger="max",
        external_chat_id=key,
        external_user_id="" if user_id in (None, "") else str(user_id),
        external_chat_type=chat_type,
        person_name=name,
        text=text,
        external_id=external_id,
    )


def channel_status():
    from django.conf import settings

    telegram = bool((settings.TELEGRAM_BOT_TOKEN or "").strip())
    max_bot = bool((settings.MAX_BOT_TOKEN or "").strip())
    return [
        {"id": "site", "label": "Чат сайта", "connected": True, "detail": "Клиент пишет на странице чата. Ответ виден ему по ссылке."},
        {
            "id": "telegram",
            "label": "Telegram",
            "connected": telegram,
            "detail": "Ответ уходит в Telegram." if telegram else "Токен бота не задан. Входящие с вебхука сохраняются, ответ остаётся в кабинете.",
        },
        {
            "id": "max",
            "label": "MAX",
            "connected": max_bot,
            "detail": "Ответ уходит в MAX." if max_bot else "Токен бота не задан. Входящие с вебхука сохраняются, ответ остаётся в кабинете.",
        },
    ]


def message_threads(messenger=""):
    from .models import Appeal, ClientMessage

    rows = Appeal.objects.filter(client_messages__isnull=False).distinct()
    if messenger in {"site", "max", "telegram"}:
        rows = rows.filter(messenger=messenger)
    rows = rows.select_related("source").prefetch_related("client_messages").order_by("-updated_at")[:80]
    result = []
    for appeal in rows:
        messages = list(appeal.client_messages.all())
        last = messages[-1] if messages else None
        waiting = bool(last and last.direction == ClientMessage.Direction.IN)
        result.append(
            {
                "appeal_id": appeal.id,
                "number": appeal.number,
                "person_name": appeal.person_name,
                "phone": appeal.phone,
                "messenger": appeal.messenger or "form",
                "messenger_label": MESSENGER_LABELS.get(appeal.messenger or "", "Форма"),
                "reply_by": "call" if appeal.channel == Appeal.Channel.CALL else "message",
                "status": appeal.status,
                "status_label": appeal.get_status_display(),
                "last_body": last.body if last else "",
                "last_direction": last.direction if last else "",
                "last_at": last.created_at if last else appeal.created_at,
                "waiting": waiting,
            }
        )
    result.sort(key=lambda item: (item["waiting"], item["last_at"]), reverse=True)
    return result


def callback_requests():
    from .models import Appeal

    rows = (
        Appeal.objects.filter(
            channel=Appeal.Channel.CALL,
            source__name="Форма на сайте",
            status__in=[Appeal.Status.NEW, Appeal.Status.IN_PROGRESS],
        )
        .select_related("source")
        .order_by("-created_at")[:40]
    )
    return [
        {
            "id": row.id,
            "number": row.number,
            "person_name": row.person_name,
            "phone": row.phone,
            "summary": row.summary,
            "created_at": row.created_at,
            "status_label": row.get_status_display(),
        }
        for row in rows
    ]


def record_call(data, actor):
    from .models import Appeal, Call

    appeal = data.get("appeal")
    direction = data["direction"]
    started = data.get("started_at") or timezone.now()
    call = Call(
        direction=direction,
        phone=data["phone"],
        person_name=data.get("person_name") or "",
        started_at=started,
        duration_seconds=data.get("duration_seconds"),
        source=data.get("source"),
        contact=data.get("contact"),
        appeal=appeal,
        recording=data.get("recording") or "",
        note=data.get("note") or "",
        is_test=data.get("is_test", False),
        created_by=actor,
    )
    if direction == Call.Direction.MISSED and appeal is None:
        lead = Appeal.objects.create(
            number=next_number("appeal", "ОБР"),
            channel=Appeal.Channel.CALL,
            source=call.source,
            phone=call.phone,
            person_name=call.person_name,
            summary="Пропущенный звонок",
            dispatcher=actor,
            status=Appeal.Status.NEW,
            is_test=call.is_test,
        )
        call.appeal = lead
        open_lead(lead, actor, contact=call.contact)
    call.save()
    return call


def create_order(
    *,
    actor,
    appeal=None,
    agent=None,
    logistician=None,
    direction=None,
    comment="",
    is_test=False,
    customer=None,
    new_customer_name="",
    new_customer_phone="",
    deceased=None,
    new_deceased_name="",
    planned_place=None,
    planned_start=None,
    planned_end=None,
):
    new_customer_name = (new_customer_name or "").strip()
    new_customer_phone = (new_customer_phone or "").strip()
    new_deceased_name = (new_deceased_name or "").strip()
    if customer and (new_customer_name or new_customer_phone):
        raise ValidationError(
            "Выберите существующий контакт или создайте новый. Вместе эти действия не сохраняются."
        )
    if deceased and new_deceased_name:
        raise ValidationError("Укажите существующего усопшего или новое ФИО.")
    if appeal and agent is None:
        agent = appeal.agent
    if appeal and appeal.is_test:
        is_test = True
    if new_deceased_name:
        deceased = Deceased.objects.create(full_name=new_deceased_name, is_test=is_test)
    order = Order.objects.create(
        number=next_number("order", "ЗАК"),
        appeal=appeal,
        deceased=deceased,
        agent=agent,
        logistician=logistician,
        direction=direction,
        planned_place=planned_place,
        planned_start=planned_start,
        planned_end=planned_end,
        comment=comment or "",
        is_test=is_test,
        stage=initial_order_stage(appeal, agent),
        attracted_by=appeal.attracted_by if appeal and appeal.attracted_by_id else None,
        settlement_status=Order.Settlement.OPEN,
        phone_withheld=bool(appeal and appeal.phone_withheld),
        morgue=appeal.morgue if appeal is not None and appeal.morgue_id else None,
        burial_place=appeal.burial_place if appeal is not None and appeal.burial_place_id else None,
    )
    if customer:
        OrderContact.objects.create(order=order, contact=customer, role=OrderContact.Role.CUSTOMER)
    elif new_customer_name or new_customer_phone:
        contact = Contact.objects.create(
            full_name=new_customer_name,
            phone=new_customer_phone,
            is_test=is_test,
            created_by=actor,
        )
        OrderContact.objects.create(order=order, contact=contact, role=OrderContact.Role.CUSTOMER)
    if appeal and appeal.status in {Appeal.Status.NEW, Appeal.Status.IN_PROGRESS}:
        before = appeal.get_status_display()
        appeal.status = Appeal.Status.ORDER_CREATED
        appeal.save(update_fields=["status", "updated_at"])
        log_change(
            actor=actor,
            entity_type="appeal",
            entity_id=appeal.id,
            field="status",
            field_label="Статус",
            old_value=before,
            new_value=appeal.get_status_display(),
            appeal=appeal,
        )
    log_change(
        actor=actor,
        entity_type="order",
        entity_id=order.id,
        field="created",
        field_label="Заказ",
        old_value="",
        new_value=order.number,
        appeal=appeal,
        order=order,
    )
    withhold_customer_phone(actor, appeal=appeal, order=order)
    order.refresh_from_db()
    return order


def catalog_line_price(product, row):
    options = product.options if isinstance(product.options, dict) else {}
    colors = [str(item) for item in options.get("colors") or [] if str(item).strip()]
    lengths = [str(item) for item in options.get("lengths") or [] if str(item).strip()]
    inscriptions = [str(item) for item in options.get("inscriptions") or [] if str(item).strip()]
    size_prices = {}
    for item in options.get("sizes") or []:
        if isinstance(item, dict) and str(item.get("name") or "").strip():
            size_prices[str(item["name"])] = Decimal(str(item["price"]))
    height_prices = {}
    for item in options.get("heights") or []:
        if isinstance(item, dict) and str(item.get("name") or "").strip():
            height_prices[str(item["name"])] = Decimal(str(item["price"]))
    if not colors and not lengths and not inscriptions and not size_prices and not height_prices:
        price = product.default_price if product.default_price is not None else Decimal("0")
        return product.name, product.unit or "", price
    row = row or {}
    picked = []
    if colors:
        color = str(row.get("color") or "").strip()
        if color not in colors:
            raise ValidationError({"lines": "Выберите цвет из списка."})
        picked.append(color)
    if inscriptions:
        inscription = str(row.get("inscription") or "").strip()
        if inscription not in inscriptions:
            raise ValidationError({"lines": "Выберите текст ленты из списка."})
        picked.append(inscription)
    if lengths:
        length = str(row.get("length") or "").strip()
        if length not in lengths:
            raise ValidationError({"lines": "Выберите длину из списка."})
        picked.append(length)
    price = product.default_price if product.default_price is not None else Decimal("0")
    if size_prices:
        size = str(row.get("size") or "").strip()
        if size not in size_prices:
            raise ValidationError({"lines": "Выберите полноту из списка."})
        picked.append(size)
        price = size_prices[size]
    if height_prices:
        height = str(row.get("height") or "").strip()
        if height not in height_prices:
            raise ValidationError({"lines": "Выберите высоту из списка."})
        picked.append(height)
        price = height_prices[height]
    label = product.name if not picked else f"{product.name} ({', '.join(picked)})"
    return label, product.unit or "", price


def _checkout_choice(value, choices, field):
    text = str(value or "").strip()
    if not text:
        return ""
    allowed = {item.value for item in choices}
    if text not in allowed:
        raise ValidationError({field: "Значение не из списка."})
    return text


def _checkout_moment(value, field):
    if value in (None, ""):
        return None
    text = str(value).strip()
    if len(text) == 10:
        day = parse_date(text)
        if day is None:
            raise ValidationError({field: "Укажите дату."})
        return timezone.make_aware(datetime.combine(day, time.min), ZoneInfo("Europe/Moscow"))
    moment = parse_datetime(text)
    if moment is None:
        raise ValidationError({field: "Укажите дату."})
    if timezone.is_naive(moment):
        moment = timezone.make_aware(moment, ZoneInfo("Europe/Moscow"))
    return moment


def _checkout_day(value, field):
    if value in (None, ""):
        return None
    day = parse_date(str(value).strip())
    if day is None:
        raise ValidationError({field: "Укажите дату."})
    return day


def submit_agent_checkout(actor, data):
    from .models import Place, Product
    from .service_prices import KM_SERVICE, SERVICE_PRICES

    if not isinstance(data, dict):
        raise ValidationError({"detail": "Данные оформления не прочитаны."})
    name = str(data.get("customer_name") or "").strip()
    phone = str(data.get("customer_phone") or "").strip()
    if not name:
        raise ValidationError({"customer_name": "Укажите ФИО заказчика."})
    email = str(data.get("client_email") or "").strip()[:200]
    address = str(data.get("client_address") or "").strip()[:400]
    route = str(data.get("route") or "").strip()[:400]
    comment = str(data.get("comment") or "").strip()
    deceased_name = str(data.get("deceased_name") or "").strip()
    burial = _checkout_choice(data.get("burial_method"), Order.Burial, "burial_method")
    origin = _checkout_choice(data.get("origin_kind"), Order.Origin, "origin_kind")
    pay_when = _checkout_choice(data.get("pay_when"), Order.PayWhen, "pay_when")
    pay_coverage = _checkout_choice(data.get("pay_coverage"), Order.PayCoverage, "pay_coverage")
    birth = _checkout_day(data.get("birth_date"), "birth_date")
    death = _checkout_day(data.get("death_date"), "death_date")
    death_place = str(data.get("death_place") or "").strip()[:300]
    if birth and death and death < birth:
        raise ValidationError({"death_date": "Дата смерти раньше даты рождения."})
    delivery_at = _checkout_moment(data.get("belongings_delivery_at"), "belongings_delivery_at")
    farewell_at = _checkout_moment(data.get("farewell_departure_at"), "farewell_departure_at")
    if delivery_at and farewell_at and farewell_at < delivery_at:
        raise ValidationError({"farewell_departure_at": "Дата выезда раньше доставки в морг."})
    related = None
    related_id = data.get("related_order_id")
    if related_id not in (None, ""):
        related = Order.objects.filter(pk=related_id, agent=actor, deleted_at__isnull=True).first()
        if related is None:
            raise ValidationError({"related_order_id": "Связать можно только свой заказ."})
    morgue = None
    morgue_id = data.get("morgue_id")
    if morgue_id not in (None, ""):
        morgue = Place.objects.filter(pk=morgue_id, is_morgue=True).first()
        if morgue is None:
            raise ValidationError({"morgue_id": "Морг не найден в списке."})
    burial_place = None
    burial_place_id = data.get("burial_place_id")
    if burial_place_id not in (None, ""):
        burial_place = Place.objects.filter(pk=burial_place_id, is_cemetery=True).first()
        if burial_place is None:
            raise ValidationError({"burial_place_id": "Место погребения не найдено в списке."})
    rows = data.get("lines") or []
    if not isinstance(rows, list):
        raise ValidationError({"lines": "Состав заказа не прочитан."})
    prepared = []
    for row in rows:
        if not isinstance(row, dict):
            raise ValidationError({"lines": "Позиция не из каталога."})
        try:
            quantity = Decimal(str(row.get("quantity") or "1"))
        except (InvalidOperation, ValueError):
            raise ValidationError({"lines": "Количество должно быть больше нуля."})
        if quantity <= 0:
            raise ValidationError({"lines": "Количество должно быть больше нуля."})
        product = None
        if row.get("product_id") not in (None, ""):
            product = Product.objects.filter(pk=row.get("product_id"), is_hidden=False).first()
            if product is None:
                raise ValidationError({"lines": "Товар не найден в каталоге."})
            line_name, unit, price = catalog_line_price(product, row)
            prepared.append(
                {
                    "product": product,
                    "name": line_name,
                    "unit": unit,
                    "price": price,
                    "quantity": quantity,
                    "delivery": "",
                }
            )
            continue
        service_name = str(row.get("name") or "").strip()
        service_price = SERVICE_PRICES.get(service_name)
        if service_price is None:
            raise ValidationError({"lines": "Позиция не из каталога."})
        prepared.append(
            {
                "product": None,
                "name": service_name,
                "unit": "км" if service_name == KM_SERVICE else "",
                "price": service_price,
                "quantity": quantity,
                "delivery": "",
            }
        )
    appeal = open_agent_order_appeal(
        actor,
        person_name=name,
        phone=phone,
        summary=comment,
        is_test=False,
    )
    if related is not None:
        appeal.is_repeat = True
        appeal.save(update_fields=["is_repeat", "updated_at"])
    order = create_order(
        actor=actor,
        appeal=appeal,
        agent=actor,
        comment=comment,
        new_customer_name=name,
        new_customer_phone=phone,
        new_deceased_name=deceased_name,
    )
    order.morgue = morgue
    order.burial_place = burial_place
    order.belongings_delivery_at = delivery_at
    order.farewell_departure_at = farewell_at
    order.burial_method = burial
    order.client_email = email
    order.client_address = address
    order.route = route
    order.origin_kind = origin
    order.pay_when = pay_when
    order.pay_coverage = pay_coverage
    order.related_order = related
    order.checked_out = True
    order.editing_open = False
    order.save(
        update_fields=[
            "morgue",
            "burial_place",
            "belongings_delivery_at",
            "farewell_departure_at",
            "burial_method",
            "client_email",
            "client_address",
            "route",
            "origin_kind",
            "pay_when",
            "pay_coverage",
            "related_order",
            "checked_out",
            "editing_open",
            "updated_at",
        ]
    )
    if deceased_name and order.deceased_id and (birth or death or death_place):
        deceased = order.deceased
        deceased.birth_date = birth
        deceased.death_date = death
        deceased.death_place = death_place
        deceased.save(update_fields=["birth_date", "death_date", "death_place", "updated_at"])
    for row in prepared:
        OrderLine.objects.create(order=order, **row)
    if prepared:
        refresh_settlement(order, actor=actor)
    order.refresh_from_db()
    return order


STAGE_RANK = {
    Order.Stage.CREATED: 0,
    Order.Stage.HANDED_TO_AGENT: 1,
    Order.Stage.IN_WORK: 2,
    Order.Stage.PAID: 3,
    Order.Stage.HANDED_TO_CONTRACTORS: 4,
    Order.Stage.SUPPLIED: 5,
    Order.Stage.COMPLETED: 6,
}


def order_stage_label(order):
    if order.stage == Order.Stage.PAID:
        if order.settlement_status == Order.Settlement.PARTIAL:
            return "Оплачен частично"
        if order.settlement_status == Order.Settlement.SETTLED:
            return "Оплачен полностью"
        return "Оплачен"
    return order.get_stage_display()


def initial_order_stage(appeal, agent):
    if agent is None:
        return Order.Stage.CREATED
    same_agent = appeal is not None and appeal.agent_id == getattr(agent, "id", agent)
    if same_agent and appeal.accepted_at:
        return Order.Stage.IN_WORK
    if appeal is not None and appeal.attracted_by_id and appeal.attracted_by_id == getattr(agent, "id", agent):
        return Order.Stage.IN_WORK
    return Order.Stage.HANDED_TO_AGENT


def move_stage(order, target, actor):
    if order.stage in {Order.Stage.CANCELLED, Order.Stage.COMPLETED}:
        return False
    if STAGE_RANK.get(order.stage, -1) >= STAGE_RANK.get(target, -1):
        return False
    old = order_stage_label(order)
    order.stage = target
    order.save(update_fields=["stage", "updated_at"])
    log_change(
        actor=actor,
        entity_type="order",
        entity_id=order.id,
        field="stage",
        field_label="Этап",
        old_value=old,
        new_value=order_stage_label(order),
        appeal=order.appeal,
        order=order,
    )
    return True


def advance_paid_stage(order, actor=None):
    if order.stage != Order.Stage.IN_WORK:
        return
    if order.settlement_status not in {Order.Settlement.PARTIAL, Order.Settlement.SETTLED}:
        return
    move_stage(order, Order.Stage.PAID, actor)


def note_contractor_progress(order, actor):
    move_stage(order, Order.Stage.HANDED_TO_CONTRACTORS, actor)
    goods = order.assignments.filter(kind=Assignment.Kind.GOODS, status=Assignment.Status.GOODS_DELIVERED)
    transport = order.assignments.filter(kind=Assignment.Kind.TRANSPORT, status=Assignment.Status.TRANSPORT_ASSIGNED)
    if goods.exists() and transport.exists():
        move_stage(order, Order.Stage.SUPPLIED, actor)


def contractor_accept_minutes():
    row = AutomationSetting.objects.filter(code="contractor_accept_minutes").first()
    if row is None or not row.minutes:
        return None
    return row.minutes


def notify_logisticians(order, text):
    from django.contrib.auth import get_user_model

    from .models import StaffRole

    users = get_user_model().objects.filter(staff_roles__role=StaffRole.Code.ADMIN_LOGISTICIAN).distinct()
    for user in users:
        notify(user, order, text)


def _loaded_order(order):
    return (
        Order.objects.select_related("morgue", "burial_place", "planned_place", "agent", "agent__staff_profile")
        .prefetch_related("lines")
        .get(pk=order.pk)
    )


def _agent_contact(order):
    agent = order.agent
    if agent is None:
        return {"name": "", "phone": ""}
    profile = getattr(agent, "staff_profile", None)
    phone = profile.phone if profile is not None and profile.phone else ""
    return {"name": display_user(agent), "phone": phone}


def _place_text(place):
    if place is None:
        return ""
    if place.address:
        return f"{place.name}, {place.address}"
    return place.name


def _is_hearse(line):
    return "катафалк" in (line.name or "").casefold()


def _line_row(line):
    return {"name": line.name, "quantity": format_quantity(line.quantity), "unit": line.unit}


def build_goods_brief(order):
    goods = [
        _line_row(line)
        for line in order.lines.all()
        if line.status != OrderLine.Status.CANCELLED and not _is_hearse(line)
    ]
    moment = order.belongings_delivery_at
    return {
        "goods": goods,
        "morgue": _place_text(order.morgue),
        "burial_place": _place_text(order.burial_place),
        "at": moment.isoformat() if moment else None,
        "agent": _agent_contact(order),
    }


def build_transport_brief(order, contractor):
    hearse = [
        _line_row(line)
        for line in order.lines.all()
        if line.status != OrderLine.Status.CANCELLED and _is_hearse(line)
    ]
    addresses = []
    if order.morgue_id:
        addresses.append({"label": "Морг", "text": _place_text(order.morgue)})
    if order.planned_place_id and order.planned_place_id != order.morgue_id:
        addresses.append({"label": "Место", "text": _place_text(order.planned_place)})
    if order.burial_place_id and order.burial_place_id not in {order.morgue_id, order.planned_place_id}:
        addresses.append({"label": "Место погребения", "text": _place_text(order.burial_place)})
    route = " → ".join(item["text"] for item in addresses) if len(addresses) >= 2 else ""
    moment = order.farewell_departure_at
    return {
        "hearse": hearse,
        "addresses": addresses,
        "route": route,
        "at": moment.isoformat() if moment else None,
        "agent": _agent_contact(order),
        "contractor_code": contractor.code or "",
    }


def handoff_assignment(order, target, contractor_code, actor):
    if target == "favorit":
        code = "favorit"
        kind = Assignment.Kind.GOODS
    elif target == "transport":
        code = contractor_code
        if code not in {"transport_1", "transport_2"}:
            raise ValidationError("Выберите транспортную компанию 1 или 2.")
        kind = Assignment.Kind.TRANSPORT
    else:
        raise ValidationError("Укажите передачу товаров Фавориту или транспорта.")
    contractor = Contractor.objects.filter(code=code).first()
    if contractor is None:
        raise ValidationError("Подрядчик для передачи не заведён.")
    order = _loaded_order(order)
    if kind == Assignment.Kind.GOODS:
        brief = build_goods_brief(order)
        work = f"Товары: {contractor.name}"
        moment = order.belongings_delivery_at
        place = order.morgue
    else:
        brief = build_transport_brief(order, contractor)
        work = f"Транспорт: {contractor.name}"
        moment = order.farewell_departure_at
        place = order.planned_place or order.morgue
    assignment = Assignment.objects.filter(order=order, kind=kind).first()
    old = ""
    now = timezone.now()
    if assignment is None:
        assignment = Assignment.objects.create(
            order=order,
            kind=kind,
            work_type=work[:200],
            contractor=contractor,
            status=Assignment.Status.PLANNED,
            accept_state=Assignment.Accept.PENDING,
            sent_at=now,
            contractor_responded_at=None,
            reminder_sent_at=None,
            task_brief=brief,
            planned_start=moment,
            place=place,
        )
    else:
        old = assignment.contractor.name if assignment.contractor_id else ""
        assignment.contractor = contractor
        assignment.work_type = work[:200]
        if assignment.status == Assignment.Status.CANCELLED:
            assignment.status = Assignment.Status.PLANNED
        assignment.accept_state = Assignment.Accept.PENDING
        assignment.sent_at = now
        assignment.contractor_responded_at = None
        assignment.reminder_sent_at = None
        assignment.task_brief = brief
        if moment is not None:
            assignment.planned_start = moment
        if place is not None:
            assignment.place = place
        assignment.save()
    log_change(
        actor=actor,
        entity_type="assignment",
        entity_id=assignment.id,
        field="contractor",
        field_label="Передача подрядчику",
        old_value=old,
        new_value=work[:200],
        order=order,
    )
    note_contractor_progress(order, actor)
    notify_handoff(order, assignment, actor)
    return assignment


def notify_handoff(order, assignment, actor):
    from django.contrib.auth import get_user_model

    from .access import has_director_access
    from .models import StaffRole

    if assignment.kind == Assignment.Kind.GOODS:
        text = f"{order.number}: заказ передан в «Фаворит»."
    else:
        name = assignment.contractor.name if assignment.contractor_id else "транспортную компанию"
        text = f"{order.number}: транспорт передан в {name}."
    actor_id = getattr(actor, "id", None)
    if order.agent_id and order.agent_id != actor_id:
        notify(order.agent, order, text)
    if has_director_access(actor):
        users = get_user_model().objects.filter(staff_roles__role=StaffRole.Code.ADMIN_LOGISTICIAN)
    else:
        users = get_user_model().objects.filter(
            staff_roles__role__in=[StaffRole.Code.DIRECTOR, StaffRole.Code.SUPERADMIN]
        )
    for user in users.distinct():
        if user.id in {actor_id, order.agent_id}:
            continue
        notify(user, order, text)


def record_contractor_decision(order, kind, decision, actor):
    if kind not in {Assignment.Kind.GOODS, Assignment.Kind.TRANSPORT}:
        raise ValidationError("Укажите товары или транспорт.")
    if decision not in {"accepted", "refused"}:
        raise ValidationError("Укажите решение: подрядчик принял или отказ.")
    assignment = (
        Assignment.objects.filter(order=order, kind=kind)
        .exclude(status=Assignment.Status.CANCELLED)
        .select_related("contractor")
        .first()
    )
    if assignment is None or not assignment.accept_state:
        raise ValidationError("Сначала передайте эту часть заказа подрядчику.")
    if decision == "accepted":
        if assignment.accept_state == Assignment.Accept.REFUSED:
            raise ValidationError("Подрядчик уже отказал. Передайте задание снова.")
        old = assignment.get_accept_state_display()
        assignment.accept_state = Assignment.Accept.ACCEPTED
        assignment.contractor_responded_at = timezone.now()
        assignment.save(update_fields=["accept_state", "contractor_responded_at", "updated_at"])
        label = assignment.contractor.name if assignment.contractor_id else "Подрядчик"
        log_change(
            actor=actor,
            entity_type="assignment",
            entity_id=assignment.id,
            field="accept_state",
            field_label="Подтверждение подрядчика",
            old_value=old,
            new_value=assignment.get_accept_state_display(),
            order=order,
        )
        notify(order.agent, order, f"{order.number}: {label} подтвердил принятие.")
        return assignment
    code = assignment.contractor.code if assignment.contractor_id else ""
    if kind == Assignment.Kind.TRANSPORT and code == "transport_1":
        log_change(
            actor=actor,
            entity_type="assignment",
            entity_id=assignment.id,
            field="accept_state",
            field_label="Подтверждение подрядчика",
            old_value=assignment.get_accept_state_display(),
            new_value="Отказ ТК 1",
            order=order,
        )
        notify_logisticians(order, f"{order.number}: ТК 1 отказала. Задание передано в ТК 2.")
        return handoff_assignment(order, "transport", "transport_2", actor)
    old = assignment.get_accept_state_display()
    assignment.accept_state = Assignment.Accept.REFUSED
    assignment.contractor_responded_at = timezone.now()
    assignment.save(update_fields=["accept_state", "contractor_responded_at", "updated_at"])
    label = assignment.contractor.name if assignment.contractor_id else "Подрядчик"
    log_change(
        actor=actor,
        entity_type="assignment",
        entity_id=assignment.id,
        field="accept_state",
        field_label="Подтверждение подрядчика",
        old_value=old,
        new_value=assignment.get_accept_state_display(),
        order=order,
    )
    notify_logisticians(order, f"{order.number}: {label} отказала.")
    return assignment


def unfinished_orders(queryset):
    return queryset.exclude(stage__in=[Order.Stage.COMPLETED, Order.Stage.CANCELLED])


def unpaid_orders(queryset):
    return queryset.exclude(stage=Order.Stage.CANCELLED).exclude(settlement_status=Order.Settlement.SETTLED)


def handed_to_contractor_orders(queryset):
    goods = Assignment.objects.filter(order=OuterRef("pk"), kind=Assignment.Kind.GOODS).exclude(
        status=Assignment.Status.CANCELLED
    )
    return unfinished_orders(queryset).annotate(has_goods=Exists(goods)).filter(has_goods=True)


def transport_assigned_orders(queryset):
    transport = Assignment.objects.filter(
        order=OuterRef("pk"),
        kind=Assignment.Kind.TRANSPORT,
        status__in=[Assignment.Status.TRANSPORT_ASSIGNED, Assignment.Status.DONE],
    )
    return unfinished_orders(queryset).annotate(has_transport=Exists(transport)).filter(
        Q(has_transport=True) | Q(transport_marked_at__isnull=False)
    )


def order_stage_board(user, orders):
    from .access import Cap, has, has_director_access

    unfinished = unfinished_orders(orders)
    unpaid = unpaid_orders(orders)
    logistician = has(user, Cap.LOGISTICS) and not has_director_access(user)
    rows = []
    for value, label in Order.Stage.choices:
        if value == Order.Stage.IN_WORK:
            rows.append({"value": "in_work", "label": "В работе", "count": unfinished.count(), "query": "open=1"})
            continue
        if value == Order.Stage.PAID:
            rows.append({"value": "unpaid", "label": "Не оплачен", "count": unpaid.count(), "query": "unpaid=1"})
            continue
        if logistician and value == Order.Stage.HANDED_TO_CONTRACTORS:
            rows.append(
                {
                    "value": "handed_goods",
                    "label": "Передан подрядчику",
                    "count": handed_to_contractor_orders(orders).count(),
                    "query": "handed=1",
                }
            )
            rows.append(
                {
                    "value": "transport_assigned",
                    "label": "Назначен транспорт",
                    "count": transport_assigned_orders(orders).count(),
                    "query": "transport=1",
                }
            )
            continue
        rows.append({"value": value, "label": label, "count": orders.filter(stage=value).count(), "query": f"stage={value}"})
    return rows


def new_logistics_orders():
    goods = Assignment.objects.filter(order=OuterRef("pk"), kind=Assignment.Kind.GOODS).exclude(
        status=Assignment.Status.CANCELLED
    )
    transport = Assignment.objects.filter(order=OuterRef("pk"), kind=Assignment.Kind.TRANSPORT).exclude(
        status=Assignment.Status.CANCELLED
    )
    pending = (
        Order.objects.filter(
            deleted_at__isnull=True,
            stage__in=[
                Order.Stage.IN_WORK,
                Order.Stage.PAID,
                Order.Stage.HANDED_TO_CONTRACTORS,
                Order.Stage.SUPPLIED,
            ],
        )
        .annotate(has_goods=Exists(goods), has_transport=Exists(transport))
        .filter(Q(has_goods=False) | Q(has_transport=False))
        .select_related("morgue", "agent")
        .order_by("-created_at", "-id")
    )
    rows = []
    for item in pending:
        rows.append(
            {
                "id": item.id,
                "number": item.number,
                "stage": item.stage,
                "stage_label": order_stage_label(item),
                "morgue": item.morgue.name if item.morgue_id else "",
                "agent_name": display_user(item.agent),
                "needs_goods": not item.has_goods,
                "needs_transport": not item.has_transport,
                "belongings_delivery_at": item.belongings_delivery_at,
                "farewell_departure_at": item.farewell_departure_at,
            }
        )
    return rows


def remind_unconfirmed_contractors():
    minutes = contractor_accept_minutes()
    if not minutes:
        return []
    deadline = timezone.now() - timedelta(minutes=minutes)
    stale = (
        Assignment.objects.filter(
            accept_state=Assignment.Accept.PENDING,
            sent_at__isnull=False,
            sent_at__lte=deadline,
            reminder_sent_at__isnull=True,
            kind__in=[Assignment.Kind.GOODS, Assignment.Kind.TRANSPORT],
        )
        .exclude(status=Assignment.Status.CANCELLED)
        .filter(order__deleted_at__isnull=True)
        .exclude(order__stage__in=[Order.Stage.CANCELLED, Order.Stage.COMPLETED])
        .select_related("order", "contractor")
    )
    reminded = []
    for assignment in stale:
        name = assignment.contractor.name if assignment.contractor_id else "Подрядчик"
        notify_logisticians(
            assignment.order,
            f"{assignment.order.number}: {name} не подтвердил принятие за {minutes} мин.",
        )
        assignment.reminder_sent_at = timezone.now()
        assignment.save(update_fields=["reminder_sent_at", "updated_at"])
        reminded.append(assignment.id)
    return reminded


def source_named(name):
    from .models import AppealSource

    source = AppealSource.objects.filter(name=name).order_by("id").first()
    if source is None:
        source = AppealSource.objects.create(name=name, is_test=False)
    return source


def mark_repeat(appeal):
    phone = appeal.phone_normalized
    repeat = False
    if phone and len(phone) >= 6:
        earlier = Appeal.objects.filter(phone_normalized=phone).exclude(pk=appeal.pk)
        contacts = Contact.objects.filter(phone_normalized=phone)
        orders = Order.objects.filter(deleted_at__isnull=True).filter(
            Q(appeal__phone_normalized=phone) | Q(order_contacts__contact__phone_normalized=phone)
        )
        if appeal.pk:
            orders = orders.exclude(appeal_id=appeal.pk)
        repeat = earlier.exists() or contacts.exists() or orders.exists()
    if appeal.is_repeat != repeat:
        appeal.is_repeat = repeat
        appeal.save(update_fields=["is_repeat", "updated_at"])


def apply_declared_appeal_kind(appeal, actor, data):
    from .models import Contact

    kind = str((data or {}).get("declared_kind") or "").strip()
    if kind == "recommendation" and not appeal.recommender_id:
        name = str((data or {}).get("recommender_name") or "").strip()[:300]
        if name:
            appeal.recommender = Contact.objects.create(
                full_name=name,
                is_test=appeal.is_test,
                created_by=actor,
            )
            appeal.save(update_fields=["recommender", "updated_at"])
    apply_appeal_origin(appeal, actor)
    if kind == "company":
        source = source_named("Заказ компании")
        if appeal.source_id != source.id:
            appeal.source = source
            appeal.save(update_fields=["source", "updated_at"])
    if kind == "repeat" and not appeal.is_repeat:
        appeal.is_repeat = True
        appeal.save(update_fields=["is_repeat", "updated_at"])


def apply_appeal_origin(appeal, actor):
    from .access import Cap, has

    fields = []
    if appeal.recommender_id:
        source = source_named("Рекомендация")
        if appeal.source_id != source.id:
            appeal.source = source
            fields.append("source")
    elif has(actor, Cap.APPEALS_POOL) and not has(actor, Cap.APPEALS_ALL):
        if appeal.attracted_by_id != actor.id:
            appeal.attracted_by = actor
            fields.append("attracted_by")
        if appeal.agent_id != actor.id:
            appeal.agent = actor
            fields.append("agent")
        source = source_named("Агент")
        if appeal.source_id != source.id:
            appeal.source = source
            fields.append("source")
        moment = timezone.now()
        if appeal.assigned_at is None:
            appeal.assigned_at = moment
            fields.append("assigned_at")
        if appeal.accepted_at is None:
            appeal.accepted_at = moment
            fields.append("accepted_at")
    if fields:
        fields.append("updated_at")
        appeal.save(update_fields=fields)
    mark_repeat(appeal)


def stamp_assignment(appeal, previous_agent_id, actor):
    if appeal.agent_id == previous_agent_id:
        sync_orders_from_appeal(appeal, actor)
        return
    if appeal.agent_id is None:
        appeal.assigned_at = None
        appeal.accepted_at = None
    else:
        appeal.assigned_at = timezone.now()
        appeal.accepted_at = timezone.now() if getattr(actor, "id", None) == appeal.agent_id else None
    appeal.save(update_fields=["assigned_at", "accepted_at", "updated_at"])
    sync_orders_from_appeal(appeal, actor)


def sync_orders_from_appeal(appeal, actor):
    for order in appeal.orders.filter(deleted_at__isnull=True):
        order.agent = appeal.agent
        if appeal.attracted_by_id:
            order.attracted_by = appeal.attracted_by
        updates = ["agent", "attracted_by", "updated_at"]
        if order.stage not in {Order.Stage.CANCELLED, Order.Stage.COMPLETED}:
            if appeal.agent_id is None:
                if order.stage in {Order.Stage.HANDED_TO_AGENT, Order.Stage.IN_WORK}:
                    order.stage = Order.Stage.CREATED
                    updates.append("stage")
            elif appeal.accepted_at:
                if order.settlement_status in {Order.Settlement.PARTIAL, Order.Settlement.SETTLED}:
                    if STAGE_RANK.get(order.stage, -1) < STAGE_RANK[Order.Stage.PAID]:
                        order.stage = Order.Stage.PAID
                        updates.append("stage")
                elif STAGE_RANK.get(order.stage, -1) < STAGE_RANK[Order.Stage.IN_WORK]:
                    order.stage = Order.Stage.IN_WORK
                    updates.append("stage")
            elif order.stage in {
                Order.Stage.CREATED,
                Order.Stage.HANDED_TO_AGENT,
                Order.Stage.IN_WORK,
            }:
                if order.stage != Order.Stage.HANDED_TO_AGENT:
                    order.stage = Order.Stage.HANDED_TO_AGENT
                    updates.append("stage")
        order.save(update_fields=updates)


def accept_minutes():
    row = AutomationSetting.objects.filter(code="agent_accept_minutes").first()
    if row is None or not row.minutes:
        return None
    return row.minutes


def next_agent_for(current):
    from django.contrib.auth import get_user_model

    from .models import StaffProfile, StaffRole

    User = get_user_model()
    profile = StaffProfile.objects.filter(user=current).first() if current is not None else None
    agents = list(
        User.objects.filter(is_active=True, staff_roles__role=StaffRole.Code.AGENT)
        .exclude(pk=getattr(current, "id", None))
        .select_related("staff_profile")
        .distinct()
    )

    def load(agent):
        appeals = Appeal.objects.filter(agent=agent, status__in=[Appeal.Status.NEW, Appeal.Status.IN_PROGRESS]).count()
        orders = (
            Order.objects.filter(agent=agent, deleted_at__isnull=True)
            .exclude(stage__in=[Order.Stage.COMPLETED, Order.Stage.CANCELLED])
            .count()
        )
        return (appeals, orders, agent.last_name, agent.first_name)

    def matches(agent):
        if profile is None or not (profile.region or profile.specialization):
            return True
        other = getattr(agent, "staff_profile", None)
        if other is None:
            return False
        if profile.region and other.region != profile.region:
            return False
        if profile.specialization and other.specialization != profile.specialization:
            return False
        return True

    same = [agent for agent in agents if matches(agent)]
    pool = same or agents
    if not pool:
        return None
    pool.sort(key=load)
    return pool[0]


def expire_unaccepted():
    minutes = accept_minutes()
    if not minutes:
        return []
    deadline = timezone.now() - timedelta(minutes=minutes)
    stale = Appeal.objects.filter(
        agent__isnull=False,
        accepted_at__isnull=True,
        assigned_at__isnull=False,
        assigned_at__lte=deadline,
    ).exclude(status__in=[Appeal.Status.REFUSED, Appeal.Status.CANCELLED, Appeal.Status.DUPLICATE])
    moved = []
    for appeal in stale.select_related("agent"):
        previous = appeal.agent
        nxt = next_agent_for(previous)
        appeal.agent = nxt
        appeal.accepted_at = None
        appeal.assigned_at = timezone.now() if nxt is not None else None
        if nxt is not None:
            appeal.phone_withheld = True
        appeal.save(update_fields=["agent", "accepted_at", "assigned_at", "phone_withheld", "updated_at"])
        sync_orders_from_appeal(appeal, previous)
        if nxt is not None:
            Order.objects.filter(appeal=appeal, deleted_at__isnull=True).update(phone_withheld=True)
        name = display_user(nxt) if nxt is not None else "пул"
        text = f"{appeal.number}: заявка не принята за {minutes} мин. Переназначение: {name}."
        from .models import StaffRole
        from django.contrib.auth import get_user_model

        dispatchers = get_user_model().objects.filter(staff_roles__role=StaffRole.Code.DISPATCHER).distinct()
        notice_order = appeal.orders.filter(deleted_at__isnull=True).order_by("-id").first()
        for user in dispatchers:
            notify(user, notice_order, text)
        if nxt is not None:
            notify(nxt, notice_order, f"{appeal.number}: заявка передана вам после просрочки принятия.")
        moved.append(appeal.id)
    return moved


def open_agent_order_appeal(actor, *, customer=None, person_name="", phone="", summary="", is_test=False):
    name = (person_name or "").strip()
    number = (phone or "").strip()
    if customer is not None:
        if not name:
            name = customer.full_name
        if not number:
            number = customer.phone
    appeal = Appeal.objects.create(
        number=next_number("appeal", "ОБР"),
        channel=Appeal.Channel.VISIT,
        person_name=name,
        phone=number,
        summary=(summary or "").strip(),
        is_test=is_test,
        agent=actor,
    )
    apply_appeal_origin(appeal, actor)
    open_lead(appeal, actor, contact=customer)
    log_change(
        actor=actor,
        entity_type="appeal",
        entity_id=appeal.id,
        field="created",
        field_label="Обращение",
        old_value="",
        new_value=appeal.number,
        appeal=appeal,
    )
    return appeal


def remember_company_handoff(order, actor):
    from .access import can_reassign_agent

    if not can_reassign_agent(actor):
        return order
    if not order.agent_id or order.agent_id == getattr(actor, "id", None):
        return order
    if order.origin_kind == Order.Origin.COMPANY:
        return order
    order.origin_kind = Order.Origin.COMPANY
    order.save(update_fields=["origin_kind", "updated_at"])
    return order


def bind_order_agent(order, previous_agent_id, actor):
    if order.agent_id == previous_agent_id:
        return order
    if order.appeal_id:
        appeal = order.appeal
        previous = appeal.agent_id
        if appeal.agent_id != order.agent_id:
            appeal.agent = order.agent
            appeal.save(update_fields=["agent", "updated_at"])
            stamp_assignment(appeal, previous, actor)
        else:
            sync_orders_from_appeal(appeal, actor)
        order.refresh_from_db()
        return remember_company_handoff(order, actor)
    if order.stage in {
        Order.Stage.CANCELLED,
        Order.Stage.COMPLETED,
        Order.Stage.PAID,
        Order.Stage.HANDED_TO_CONTRACTORS,
        Order.Stage.SUPPLIED,
    }:
        return remember_company_handoff(order, actor)
    if order.agent_id is None:
        if order.stage in {Order.Stage.HANDED_TO_AGENT, Order.Stage.IN_WORK}:
            old = order_stage_label(order)
            order.stage = Order.Stage.CREATED
            order.save(update_fields=["stage", "updated_at"])
            log_change(
                actor=actor,
                entity_type="order",
                entity_id=order.id,
                field="stage",
                field_label="Этап",
                old_value=old,
                new_value=order_stage_label(order),
                order=order,
            )
        return order
    if order.stage == Order.Stage.CREATED:
        move_stage(order, Order.Stage.HANDED_TO_AGENT, actor)
        return remember_company_handoff(order, actor)
    elif order.stage == Order.Stage.IN_WORK:
        old = order_stage_label(order)
        order.stage = Order.Stage.HANDED_TO_AGENT
        order.save(update_fields=["stage", "updated_at"])
        log_change(
            actor=actor,
            entity_type="order",
            entity_id=order.id,
            field="stage",
            field_label="Этап",
            old_value=old,
            new_value=order_stage_label(order),
            order=order,
        )
    return remember_company_handoff(order, actor)


def accept_appeal(appeal, actor):
    from rest_framework.exceptions import PermissionDenied

    if appeal.agent_id not in (None, actor.id):
        raise PermissionDenied("Это обращение другого агента.")
    if appeal.accepted_at and appeal.agent_id == actor.id:
        return appeal
    appeal.agent = actor
    moment = timezone.now()
    if appeal.assigned_at is None:
        appeal.assigned_at = moment
    appeal.accepted_at = moment
    if appeal.status == Appeal.Status.NEW:
        appeal.status = Appeal.Status.IN_PROGRESS
    appeal.save(update_fields=["agent", "assigned_at", "accepted_at", "status", "updated_at"])
    sync_orders_from_appeal(appeal, actor)
    sync_deal_with_appeal_agent(appeal)
    return appeal


def tenure_label(user):
    start = getattr(user, "date_joined", None)
    if start is None:
        return "нет даты"
    days = max((timezone.now() - start).days, 0)
    years, rest = divmod(days, 365)
    months = rest // 30
    parts = []
    if years:
        parts.append(f"{years} г.")
    parts.append(f"{months} мес.")
    return " ".join(parts)


def _order_total(order):
    return sum((line.amount for line in order.lines.all()), Decimal("0"))


def agent_commission(amount):
    amount = money(amount) or Decimal("0")
    if amount <= 0:
        return Decimal("0.00")
    rate = Decimal("0.15") if amount <= Decimal("200000") else Decimal("0.18")
    return money(amount * rate)


def agent_order_book(agent):
    orders = (
        Order.objects.filter(agent=agent, deleted_at__isnull=True)
        .exclude(stage=Order.Stage.CANCELLED)
        .prefetch_related("lines")
    )
    total = Decimal("0")
    commission = Decimal("0")
    for order in orders:
        amount = _order_total(order)
        total += amount
        commission += agent_commission(amount)
    return total, commission


def surname_initials(full_name):
    parts = [part for part in str(full_name or "").split() if part]
    if not parts:
        return ""
    initials = " ".join(f"{part[0].upper()}." for part in parts[1:])
    return f"{parts[0]} {initials}".strip()


def director_desk():
    from django.contrib.auth import get_user_model

    from .models import StaffRole

    tones = {
        Order.Stage.CANCELLED: "red",
        Order.Stage.CREATED: "yellow",
        Order.Stage.HANDED_TO_AGENT: "green",
        Order.Stage.IN_WORK: "green",
        Order.Stage.PAID: "dark",
        Order.Stage.HANDED_TO_CONTRACTORS: "dark",
        Order.Stage.SUPPLIED: "dark",
        Order.Stage.COMPLETED: "gray",
    }
    orders = (
        Order.objects.filter(deleted_at__isnull=True)
        .select_related("agent", "appeal__dispatcher", "planned_place", "accepted_by", "deceased")
        .prefetch_related("lines", "payments")
        .order_by("-created_at")[:40]
    )
    desk_orders = []
    for order in orders:
        address = order.client_address.strip()
        if not address and order.planned_place_id:
            address = order.planned_place.name
        if not address:
            address = order.route.strip() or "н/д"
        dispatcher = None
        if order.appeal_id and order.appeal.dispatcher_id:
            dispatcher = order.appeal.dispatcher
        elif order.accepted_by_id:
            dispatcher = order.accepted_by
        desk_orders.append(
            {
                "id": order.id,
                "number": order.number,
                "created_at": order.created_at,
                "address": address,
                "deceased_short": surname_initials(order.deceased.full_name) if order.deceased_id else "",
                "stage": order.stage,
                "stage_label": order_stage_label(order),
                "tone": tones.get(order.stage, "yellow"),
                "agent_name": display_user(order.agent) if order.agent_id else "не назначен",
                "dispatcher_name": display_user(dispatcher) if dispatcher else "не указан",
                "total": format_money(_order_total(order)),
                "paid": format_money(
                    sum(
                        (payment.amount for payment in order.payments.all() if not payment.awaiting_provider),
                        Decimal("0"),
                    )
                ),
            }
        )

    rating = []
    agents = (
        get_user_model()
        .objects.filter(is_active=True, staff_roles__role=StaffRole.Code.AGENT)
        .distinct()
    )
    for agent in agents:
        owned = Order.objects.filter(agent=agent, deleted_at__isnull=True).prefetch_related("lines")
        completed = [item for item in owned if item.stage == Order.Stage.COMPLETED]
        cancelled = sum(1 for item in owned if item.stage == Order.Stage.CANCELLED)
        success = len(completed)
        total = len(list(owned))
        closed = success + cancelled
        rate = round(100 * success / closed, 2) if closed else None
        revenue = Decimal("0")
        small = 0
        for item in completed:
            amount = _order_total(item)
            revenue += amount
            if Decimal("0") < amount < Decimal("10000"):
                small += 1
        own = owned.filter(Q(attracted_by=agent) | Q(appeal__source__name="Агент")).distinct().count()
        if rate is None:
            tone = "gray"
        elif rate >= 75:
            tone = "green"
        elif rate >= 50:
            tone = "yellow"
        else:
            tone = "red"
        rating.append(
            {
                "agent_id": agent.id,
                "name": display_user(agent),
                "tenure": tenure_label(agent),
                "revenue": format_money(revenue),
                "average": format_money(revenue / success) if success else format_money(Decimal("0")),
                "success": success,
                "small": small,
                "failed": cancelled,
                "own": own,
                "total": total,
                "rate": rate,
                "tone": tone,
                "_revenue": revenue,
                "_average": (revenue / success) if success else Decimal("0"),
            }
        )
    rating.sort(key=lambda row: row["_revenue"], reverse=True)
    counted = [row for row in rating if row["total"]]

    def mean(values):
        if not values:
            return Decimal("0")
        return sum((Decimal(str(value)) for value in values), Decimal("0")) / len(values)

    rates = [row["rate"] for row in counted if row["rate"] is not None]
    average = {
        "revenue": format_money(mean([row["_revenue"] for row in counted])),
        "average": format_money(mean([row["_average"] for row in counted])),
        "success": f"{mean([row['success'] for row in counted]):.2f}".replace(".", ","),
        "small": f"{mean([row['small'] for row in counted]):.2f}".replace(".", ","),
        "failed": f"{mean([row['failed'] for row in counted]):.2f}".replace(".", ","),
        "own": f"{mean([row['own'] for row in counted]):.2f}".replace(".", ","),
        "total": f"{mean([row['total'] for row in counted]):.2f}".replace(".", ","),
        "rate": round(sum(rates) / len(rates), 2) if rates else None,
    }
    for row in rating:
        row.pop("_revenue")
        row.pop("_average")
    return desk_orders, rating, average


def agent_kpi(agent):
    orders = Order.objects.filter(agent=agent, deleted_at__isnull=True)
    completed = orders.filter(stage=Order.Stage.COMPLETED)
    completed_count = completed.count()
    self_sourced = orders.filter(Q(attracted_by=agent) | Q(appeal__source__name="Агент")).distinct().count()
    spans = []
    for appeal in Appeal.objects.filter(agent=agent, accepted_at__isnull=False, assigned_at__isnull=False):
        spans.append((appeal.accepted_at - appeal.assigned_at).total_seconds() / 60)
    accept_avg = round(sum(spans) / len(spans), 1) if spans else None
    with_deadline = 0
    on_time = 0
    unmarked = 0
    for order in completed:
        deadline = order.planned_end or order.farewell_departure_at
        if deadline is None:
            continue
        with_deadline += 1
        if order.actual_end is None:
            unmarked += 1
        elif order.actual_end <= deadline:
            on_time += 1
    scores = list(
        completed.exclude(client_rating__isnull=True).values_list("client_rating__score", flat=True)
    )
    clean = completed.filter(complaints__isnull=True).distinct().count()
    orders_total, commission = agent_order_book(agent)
    return {
        "agent_id": agent.id,
        "agent_name": display_user(agent),
        "completed_orders": completed_count,
        "self_sourced_orders": self_sourced,
        "accept_minutes_avg": accept_avg,
        "accept_samples": len(spans),
        "deadline_with": with_deadline,
        "deadline_on_time": on_time,
        "deadline_unmarked": unmarked,
        "deadline_share": round(on_time / (with_deadline - unmarked), 2) if with_deadline - unmarked else None,
        "without_complaint": clean,
        "without_complaint_share": round(clean / completed_count, 2) if completed_count else None,
        "rating_avg": round(sum(scores) / len(scores), 2) if scores else None,
        "rating_count": len(scores),
        "orders_total": format_money(orders_total),
        "agent_percent": format_money(commission),
        "accept_limit_minutes": accept_minutes(),
    }


def cash_book(user):
    from django.db.models import Sum

    from .access import Cap, has
    from .models import Payment

    orders = Order.objects.filter(deleted_at__isnull=True).exclude(stage=Order.Stage.CANCELLED)
    if not has(user, Cap.FINANCES):
        orders = orders.filter(agent=user)
    orders = orders.select_related("agent").prefetch_related("lines", "payments").order_by("-created_at")
    rows = []
    debit = Decimal("0")
    credit = Decimal("0")
    for order in orders:
        order_debit = _order_total(order)
        order_credit = sum(
            (payment.amount for payment in order.payments.all() if not payment.awaiting_provider),
            Decimal("0"),
        )
        debit += order_debit
        credit += order_credit
        rows.append(
            {
                "order_id": order.id,
                "order_number": order.number,
                "debit": format_money(order_debit),
                "credit": format_money(order_credit),
                "agent_name": display_user(order.agent) if order.agent_id else "",
            }
        )
    received = Payment.objects.filter(order__in=orders, awaiting_provider=False)
    cash_open = received.filter(method=Payment.Method.CASH, reconciled=False)
    card_paid = received.filter(method__in=[Payment.Method.CARD, Payment.Method.TERMINAL])
    cash_total = cash_open.aggregate(total=Sum("amount"))["total"] or Decimal("0")
    card_total = card_paid.aggregate(total=Sum("amount"))["total"] or Decimal("0")
    items = [
        {
            "id": row.id,
            "order_id": row.order_id,
            "order_number": row.order.number,
            "amount": f"{row.amount:.2f}",
            "paid_on": row.paid_on.isoformat() if row.paid_on else None,
            "agent_name": display_user(row.order.agent),
        }
        for row in cash_open.select_related("order", "order__agent").order_by("-paid_on", "-id")
    ]
    return {
        "total": format_money(cash_total),
        "count": len(items),
        "items": items,
        "cash_on_hand": format_money(cash_total),
        "card_paid": format_money(card_total),
        "revenue": format_money(credit),
        "orders_total": format_money(debit),
        "debit": format_money(debit),
        "credit": format_money(credit),
        "rows": rows,
    }
