from django.db.models import Q
from rest_framework.exceptions import NotFound, PermissionDenied

from .models import Appeal, Deal, Order, StaffRole, StaffTask


class Cap:
    SETTINGS = "settings"
    MANAGE_SUPERADMINS = "manage_superadmins"
    APPEALS_ALL = "appeals_all"
    APPEALS_POOL = "appeals_pool"
    APPEALS_WRITE = "appeals_write"
    ASSIGN_AGENT = "assign_agent"
    CONTACTS_ALL = "contacts_all"
    CONTACTS_SCOPED = "contacts_scoped"
    CONTACTS_WRITE = "contacts_write"
    ORDERS_ALL = "orders_all"
    ORDERS_OWN = "orders_own"
    ORDERS_WRITE = "orders_write"
    LOGISTICS = "logistics"
    FINANCES = "finances"
    OWN_PAYMENTS = "own_payments"
    RECORD_ANY_PAYMENT = "record_any_payment"
    CONFIRM_PAYMENTS = "confirm_payments"
    APPROVE = "approve"
    CALLS = "calls"
    REPORTS = "reports"
    DIRECTORIES_WRITE = "directories_write"
    CATALOG_READ = "catalog_read"
    SOURCES_READ = "sources_read"
    PLACES_READ = "places_read"
    TASKS_READ = "tasks_read"
    TASKS_CALLBACK = "tasks_callback"
    DOCUMENTS = "documents"
    CLOSE_ORDER = "close_order"
    ORDER_INTAKE = "order_intake"
    ANNUL_ORDER = "annul_order"
    DELETE_ORDER = "delete_order"


ALL_CAPS = frozenset(value for key, value in vars(Cap).items() if key.isupper())
DIRECTOR_ROLES = (StaffRole.Code.DIRECTOR, StaffRole.Code.SUPERADMIN)

ROLE_CAPS = {
    StaffRole.Code.SUPERADMIN: ALL_CAPS,
    "director": frozenset(
        {
            Cap.APPEALS_ALL,
            Cap.APPEALS_WRITE,
            Cap.CONTACTS_ALL,
            Cap.ORDERS_ALL,
            Cap.FINANCES,
            Cap.CONFIRM_PAYMENTS,
            Cap.APPROVE,
            Cap.CLOSE_ORDER,
            Cap.ANNUL_ORDER,
            Cap.DELETE_ORDER,
            Cap.REPORTS,
            Cap.SOURCES_READ,
            Cap.CATALOG_READ,
            Cap.PLACES_READ,
            Cap.TASKS_READ,
        }
    ),
    "dispatcher": frozenset(
        {
            Cap.APPEALS_ALL,
            Cap.APPEALS_WRITE,
            Cap.ASSIGN_AGENT,
            Cap.CONTACTS_ALL,
            Cap.CONTACTS_WRITE,
            Cap.CALLS,
            Cap.TASKS_CALLBACK,
            Cap.SOURCES_READ,
            Cap.ORDERS_ALL,
            Cap.ORDER_INTAKE,
        }
    ),
    "admin_logistician": frozenset(
        {
            Cap.SETTINGS,
            Cap.CONTACTS_ALL,
            Cap.CONTACTS_WRITE,
            Cap.ORDERS_ALL,
            Cap.ORDERS_WRITE,
            Cap.LOGISTICS,
            Cap.DIRECTORIES_WRITE,
            Cap.CATALOG_READ,
            Cap.SOURCES_READ,
            Cap.PLACES_READ,
            Cap.TASKS_READ,
            Cap.DOCUMENTS,
        }
    ),
    "agent": frozenset(
        {
            Cap.APPEALS_POOL,
            Cap.APPEALS_WRITE,
            Cap.CONTACTS_SCOPED,
            Cap.CONTACTS_WRITE,
            Cap.ORDERS_OWN,
            Cap.ORDERS_WRITE,
            Cap.OWN_PAYMENTS,
            Cap.CATALOG_READ,
            Cap.SOURCES_READ,
            Cap.DOCUMENTS,
            Cap.TASKS_READ,
        }
    ),
}

def capabilities_for(user):
    if not user or not getattr(user, "is_authenticated", False):
        return frozenset()
    cached = getattr(user, "_crm_caps", None)
    if cached is not None:
        return cached
    caps = set()
    for code in user.staff_roles.values_list("role", flat=True):
        caps |= set(ROLE_CAPS.get(code, ()))
    user._crm_caps = frozenset(caps)
    return user._crm_caps


def has(user, cap):
    return cap in capabilities_for(user)


def require(user, *caps):
    if not any(has(user, cap) for cap in caps):
        raise PermissionDenied("Недостаточно прав для этого действия.")


def agent_only(user):
    if not user or not getattr(user, "is_authenticated", False):
        return False
    roles = set(user.staff_roles.values_list("role", flat=True))
    office_roles = (*DIRECTOR_ROLES, StaffRole.Code.DISPATCHER, StaffRole.Code.ADMIN_LOGISTICIAN)
    return StaffRole.Code.AGENT in roles and not roles.intersection(office_roles)


def has_director_access(user):
    if not user or not getattr(user, "is_authenticated", False):
        return False
    return user.staff_roles.filter(role__in=DIRECTOR_ROLES).exists()


def can_reassign_agent(user):
    return has(user, Cap.ASSIGN_AGENT) or has_director_access(user)


_LOGISTICS_STAGES = frozenset(
    {
        Order.Stage.IN_WORK,
        Order.Stage.PAID,
        Order.Stage.HANDED_TO_CONTRACTORS,
        Order.Stage.SUPPLIED,
        Order.Stage.COMPLETED,
    }
)


def dispatch_desk(user):
    return (
        has(user, Cap.ORDER_INTAKE)
        and has(user, Cap.ORDERS_ALL)
        and not has_director_access(user)
    )


def logistics_desk(user):
    return (
        has(user, Cap.LOGISTICS)
        and not has(user, Cap.APPEALS_ALL)
        and not has(user, Cap.ORDER_INTAKE)
        and not has_director_access(user)
    )


def logistics_sees_order(order):
    if order.stage in _LOGISTICS_STAGES:
        return True
    return order.stage == Order.Stage.CANCELLED and order.accepted_at is not None


def visible_appeals(user):
    queryset = Appeal.objects.all()
    if has(user, Cap.APPEALS_ALL):
        return queryset
    if has(user, Cap.APPEALS_POOL):
        return queryset.filter(agent=user)
    return queryset.none()


def visible_orders(user):
    queryset = Order.objects.filter(deleted_at__isnull=True)
    if logistics_desk(user):
        return queryset.filter(
            Q(stage__in=_LOGISTICS_STAGES) | Q(stage=Order.Stage.CANCELLED, accepted_at__isnull=False)
        )
    if has(user, Cap.ORDERS_ALL):
        return queryset
    if has(user, Cap.ORDERS_OWN):
        return queryset.filter(agent=user)
    return queryset.none()


def can_see_order(user, order):
    if logistics_desk(user):
        return logistics_sees_order(order)
    if has(user, Cap.ORDERS_ALL):
        return True
    return has(user, Cap.ORDERS_OWN) and order.agent_id == user.id


def order_or_404(user, pk):
    order = Order.objects.filter(pk=pk, deleted_at__isnull=True).first()
    if order is None or not can_see_order(user, order):
        raise NotFound("Заказ не найден.")
    if agent_only(user) and order.stage in {Order.Stage.COMPLETED, Order.Stage.CANCELLED}:
        raise PermissionDenied("Заказ закрыт директором. Карточка для просмотра недоступна.")
    return order


def sees_all_customer_phones(user):
    return has(user, Cap.APPEALS_ALL) or has(user, Cap.ORDERS_ALL) or has(user, Cap.CONTACTS_ALL)


def hides_customer_phone(user, appeal=None, order=None):
    if not user or not getattr(user, "is_authenticated", False):
        return False
    if sees_all_customer_phones(user):
        return False
    hidden = False
    if appeal is not None and appeal.phone_withheld and appeal.agent_id == user.id:
        hidden = True
    if order is not None and order.agent_id == user.id:
        if order.phone_withheld:
            hidden = True
        appeal_row = getattr(order, "appeal", None)
        if appeal_row is not None and appeal_row.phone_withheld:
            hidden = True
    return hidden


def hides_contact_phone(user, contact):
    if not user or not getattr(user, "is_authenticated", False):
        return False
    if sees_all_customer_phones(user) or contact.created_by_id == user.id:
        return False
    linked = contact.order_links.filter(order__agent=user, order__deleted_at__isnull=True).filter(
        Q(order__phone_withheld=True) | Q(order__appeal__phone_withheld=True)
    )
    if linked.exists():
        return True
    if not contact.phone_normalized:
        return False
    return Appeal.objects.filter(
        agent=user,
        phone_withheld=True,
        phone_normalized=contact.phone_normalized,
    ).exists()


def sees_order_money(user, order):
    if not can_see_order(user, order):
        return False
    if has(user, Cap.FINANCES) or has(user, Cap.LOGISTICS):
        return True
    return has(user, Cap.OWN_PAYMENTS) and order.agent_id == user.id


def order_form_locked(user, order):
    if not order.checked_out:
        return False
    return not (order.editing_open and has_director_access(user))


def order_access(user, order):
    see = can_see_order(user, order)
    own = order.agent_id == user.id
    desk = agent_only(user)
    write = see and has(user, Cap.ORDERS_WRITE) and (has(user, Cap.ORDERS_ALL) or own) and not desk
    intake = see and has(user, Cap.ORDER_INTAKE) and not desk
    director_fill = see and has_director_access(user)
    logistics = see and has(user, Cap.LOGISTICS)
    dispatch = see and dispatch_desk(user)
    money = sees_order_money(user, order)
    closed = order.stage in {Order.Stage.COMPLETED, Order.Stage.CANCELLED}
    locked = order_form_locked(user, order)
    form = (write or intake or director_fill) and not locked
    return {
        "edit_summary": form,
        "intake_only": intake and not write,
        "edit_stage": write and not locked,
        "accept_order": intake,
        "take_appeal": (
            see
            and own
            and has(user, Cap.APPEALS_POOL)
            and not has(user, Cap.APPEALS_ALL)
            and order.stage == Order.Stage.HANDED_TO_AGENT
        ),
        "edit_logistics": logistics or dispatch,
        "mark_ready": dispatch,
        "edit_lines": form and (write or director_fill),
        "add_lines": form and (write or intake or director_fill),
        "edit_contacts": form,
        "edit_deceased": form,
        "finish_checkout": see and not order.checked_out and (write or intake or director_fill),
        "open_editing": see and has_director_access(user) and order.checked_out and not order.editing_open,
        "close_editing": see and has_director_access(user) and order.editing_open,
        "see_money": money,
        "see_settlement": money,
        "edit_settlement": False,
        "record_payment": money and not closed and (
            has(user, Cap.RECORD_ANY_PAYMENT) or (own and has(user, Cap.OWN_PAYMENTS))
        ),
        "confirm_payment": money and has(user, Cap.CONFIRM_PAYMENTS),
        "set_discount": write and not locked,
        "decide_approval": see and has(user, Cap.APPROVE),
        "handoff": logistics or director_fill,
        "edit_documents": write and has(user, Cap.DOCUMENTS),
        "request_change": (
            (desk and see and own and not closed)
            or (dispatch and see and not closed)
            or (logistics_desk(user) and see and not closed and order.checked_out)
        ),
        "close_order": see and has(user, Cap.CLOSE_ORDER),
        "annul_order": see and has(user, Cap.ANNUL_ORDER),
        "delete_order": see and has(user, Cap.DELETE_ORDER),
        "request_cancellation": see and not has(user, Cap.ANNUL_ORDER),
        "reconcile_payment": money and has(user, Cap.CONFIRM_PAYMENTS),
    }


def assert_desk_dispatcher(person):
    if person is None:
        return
    user_id = getattr(person, "id", person)
    roles = set(StaffRole.objects.filter(user_id=user_id).values_list("role", flat=True))
    if not roles.intersection({StaffRole.Code.DISPATCHER, *DIRECTOR_ROLES}):
        raise PermissionDenied("Выберите диспетчера, директора или суперадминистратора.")


def assert_can_edit_appeal(user, appeal, new_agent):
    if not has(user, Cap.APPEALS_WRITE):
        raise PermissionDenied("Недостаточно прав, чтобы менять обращение.")
    if has(user, Cap.APPEALS_ALL):
        return
    if appeal.agent_id != user.id:
        if appeal.agent_id is None:
            raise PermissionDenied("Сначала примите заявку из пула.")
        raise PermissionDenied("Агенту видны только свои обращения.")
    if getattr(new_agent, "id", new_agent) != user.id:
        raise PermissionDenied("Агент не снимает обращение с себя и не передаёт его другому.")


def visible_contacts(user):
    from .models import Contact

    queryset = Contact.objects.all()
    if has(user, Cap.CONTACTS_ALL):
        return queryset
    if has(user, Cap.CONTACTS_SCOPED):
        return queryset.filter(Q(created_by=user) | Q(order_links__order__agent=user)).distinct()
    return queryset.none()


def visible_companies(user):
    from .models import Company

    queryset = Company.objects.all()
    if has(user, Cap.CONTACTS_ALL):
        return queryset
    if has(user, Cap.CONTACTS_SCOPED):
        return queryset.filter(
            Q(created_by=user)
            | Q(contacts__created_by=user)
            | Q(contacts__order_links__order__agent=user)
        ).distinct()
    return queryset.none()


AGENT_ORDER_LOCKED = (
    "После кнопки «Оформить заказ» агент карточку не меняет. "
    "Сведения диспетчера и уже отправленные данные правятся запросом директору."
)
AGENT_SUPPLEMENTS = ("comment", "first_contact", "morgue", "burial_place")
PLACE_LOCKS = {"morgue": "morgue_id", "burial_place": "burial_place_id"}


def assert_agent_supplements(order, attrs):
    if "agent" in attrs:
        incoming = attrs.pop("agent")
        incoming_id = None if incoming is None else getattr(incoming, "id", incoming)
        if incoming_id != order.agent_id:
            raise PermissionDenied("Агент не снимает заказ с себя и не передаёт его другому.")
    for field in list(attrs):
        if field not in AGENT_SUPPLEMENTS:
            raise PermissionDenied(AGENT_ORDER_LOCKED)
        if field in PLACE_LOCKS:
            if order.checked_out:
                incoming = attrs[field]
                incoming_id = None if incoming is None else getattr(incoming, "id", incoming)
                if incoming_id != getattr(order, PLACE_LOCKS[field]):
                    raise PermissionDenied(AGENT_ORDER_LOCKED)
                attrs.pop(field)
            continue
        current = str(getattr(order, field) or "").strip()
        incoming = str(attrs[field] or "").strip()
        if current and incoming != current:
            raise PermissionDenied(AGENT_ORDER_LOCKED)
        if incoming == current:
            attrs.pop(field)


def visible_deals(user):
    queryset = Deal.objects.all()
    if has(user, Cap.APPEALS_ALL) or has(user, Cap.LOGISTICS):
        return queryset
    if has(user, Cap.APPEALS_POOL):
        return queryset.filter(agent=user)
    return queryset.none()


def visible_tasks(user):
    queryset = StaffTask.objects.exclude(order__deleted_at__isnull=False)
    if has(user, Cap.SETTINGS) or (has(user, Cap.TASKS_READ) and has(user, Cap.ORDERS_ALL)):
        return queryset
    if has(user, Cap.TASKS_CALLBACK) and has(user, Cap.APPEALS_ALL):
        return queryset.filter(Q(kind=StaffTask.Kind.CALLBACK) | Q(appeal__isnull=False))
    if has(user, Cap.APPEALS_POOL) or has(user, Cap.ORDERS_OWN):
        return queryset.filter(Q(assignee=user) | Q(appeal__agent=user) | Q(order__agent=user))
    return queryset.none()


def visible_deceased(user):
    from .models import Deceased

    queryset = Deceased.objects.all()
    if has(user, Cap.ORDERS_ALL) or has(user, Cap.SETTINGS):
        return queryset
    if has(user, Cap.ORDERS_OWN):
        return queryset.filter(orders__agent=user).distinct()
    return queryset.none()
