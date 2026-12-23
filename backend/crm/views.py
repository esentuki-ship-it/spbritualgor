from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation

from django.contrib.auth import authenticate, get_user_model
from django.conf import settings
from django.db import transaction
from django.db.models import Count, Exists, F, OuterRef, Q, Sum
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import viewsets
from rest_framework.pagination import PageNumberPagination
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.authtoken.models import Token

from .access import (
    Cap,
    AGENT_ORDER_LOCKED,
    agent_only,
    assert_agent_supplements,
    assert_can_edit_appeal,
    assert_desk_dispatcher,
    can_reassign_agent,
    can_see_order,
    capabilities_for,
    has,
    has_director_access,
    order_access,
    order_or_404,
    require,
    sees_order_money,
    hides_contact_phone,
    hides_customer_phone,
    sees_all_customer_phones,
    visible_appeals,
    visible_companies,
    visible_contacts,
    visible_deals,
    visible_deceased,
    visible_orders,
    visible_tasks,
)
from .idempotency import IdempotentCreateMixin, guarded
from .models import (
    Appeal,
    AppealSource,
    Assignment,
    AutomationSetting,
    Call,
    Company,
    Contact,
    Contractor,
    Crew,
    Deal,
    Deceased,
    Document,
    Funnel,
    HistoryEntry,
    Notification,
    CatalogSection,
    Order,
    OrderChangeRequest,
    StaffRole,
    OrderContact,
    OrderLine,
    Payment,
    Place,
    Product,
    ServiceDirection,
    StaffTask,
    Vehicle,
)
from .service_prices import service_catalog, service_offer
from .serializers import (
    ProductSerializer,
    SalesProductSerializer,
    AppealSerializer,
    AssignmentSerializer,
    AutomationSettingSerializer,
    CallSerializer,
    CompanySerializer,
    ContactSerializer,
    DealSerializer,
    FunnelSerializer,
    DeceasedSerializer,
    DocumentSerializer,
    HistorySerializer,
    OrderContactSerializer,
    OrderDetailSerializer,
    OrderLineSerializer,
    OrderSerializer,
    PaymentSerializer,
    TaskSerializer,
)
from .services import (
    APPEAL_LABELS,
    appeal_snapshot,
    count_conflicting_assignments,
    director_desk,
    create_order,
    find_overlaps,
    accept_appeal,
    agent_kpi,
    cash_book,
    apply_appeal_origin,
    apply_declared_appeal_kind,
    bind_order_agent,
    expire_unaccepted,
    find_phone_matches,
    funnel_for_source,
    catalog_line_price,
    log_change,
    log_diff,
    move_stage,
    next_number,
    notify,
    notify_directors,
    mark_will_call,
    open_lead,
    record_call,
    submit_feedback,
    add_client_message,
    feedback_payload,
    message_threads,
    callback_requests,
    accept_telegram_update,
    accept_max_update,
    channel_status,
    contractor_accept_minutes,
    handoff_assignment,
    new_logistics_orders,
    note_contractor_progress,
    handed_to_contractor_orders,
    order_stage_board,
    order_stage_label,
    transport_assigned_orders,
    unfinished_orders,
    unpaid_orders,
    record_contractor_decision,
    remind_unconfirmed_contractors,
    mark_order_paid,
    refresh_settlement,
    submit_agent_checkout,
    source_named,
    stamp_assignment,
    sync_deal_with_appeal_agent,
    withhold_customer_phone,
)
from .utils import display_user, format_money

User = get_user_model()


def choices_of(enum):
    return [{"value": value, "label": label} for value, label in enum.choices]


DEMO_USERS = {
    "director": "demo",
    "dispatcher": "dispatcher",
    "admin_logistician": "logistician",
    "agent": "agent-one",
}


def me_payload(user):
    roles = list(user.staff_roles.all())
    return {
        "id": user.id,
        "username": user.get_username(),
        "name": display_user(user),
        "roles": [link.role for link in roles],
        "role_labels": [link.get_role_display() for link in roles],
        "capabilities": sorted(capabilities_for(user)),
        "permissions_enforced": True,
    }


class HealthView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        return Response({"ok": True})


class MetaView(APIView):
    def get(self, request):
        return Response(
            {
                "permissions_enforced": True,
                "appeal_statuses": choices_of(Appeal.Status),
                "appeal_channels": choices_of(Appeal.Channel),
                "order_stages": choices_of(Order.Stage),
                "settlement_statuses": choices_of(Order.Settlement),
                "line_statuses": choices_of(OrderLine.Status),
                "line_deliveries": choices_of(OrderLine.Delivery),
                "assignment_statuses": choices_of(Assignment.Status),
                "payment_methods": choices_of(Payment.Method),
                "payment_confirms": choices_of(Payment.Confirm),
                "document_approvals": choices_of(Document.Approval),
                "contact_roles": choices_of(OrderContact.Role),
                "preferred_channels": choices_of(Contact.Preferred),
                "task_kinds": choices_of(StaffTask.Kind),
                "task_statuses": choices_of(StaffTask.Status),
                "approval_states": choices_of(Order.Approval),
                "deal_stages": choices_of(Deal.Stage),
                "deal_outcomes": choices_of(Deal.Outcome),
                "call_directions": choices_of(Call.Direction),
            }
        )


@method_decorator(never_cache, name="dispatch")
class LoginView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        username = str(request.data.get("username", "")).strip()
        password = str(request.data.get("password", ""))
        user = authenticate(request, username=username, password=password)
        if user is None and username:
            matches = get_user_model().objects.filter(username__iexact=username)
            if matches.count() == 1:
                user = authenticate(request, username=matches.get().get_username(), password=password)
        if user is None:
            return Response({"detail": "Неверное имя или пароль."}, status=400)
        token, _ = Token.objects.get_or_create(user=user)
        # The cabinet obtains the current profile from /api/me/ once authenticated.
        if request.query_params.get("token_only") == "1":
            return Response({"token": token.key})
        return Response({"token": token.key, "user": me_payload(user)})


class DemoLoginView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        from django.conf import settings

        if not settings.DEMO_LOGIN:
            return Response(status=404)
        role = str(request.data.get("role") or "director").strip()
        username = DEMO_USERS.get(role)
        if username is None:
            return Response({"detail": "Неизвестная демонстрационная роль."}, status=400)
        user = User.objects.filter(username=username).first()
        if user is None:
            return Response(
                {"detail": "Демонстрационный сотрудник не создан. Выполните seed_demo."},
                status=400,
            )
        token, _ = Token.objects.get_or_create(user=user)
        return Response({"token": token.key, "user": me_payload(user)})


class LogoutView(APIView):
    def post(self, request):
        Token.objects.filter(user=request.user).delete()
        return Response({"ok": True})


class MeView(APIView):
    def get(self, request):
        return Response(me_payload(request.user))


def open_order_counts(user_ids):
    from .models import Order

    closed = [Order.Stage.COMPLETED, Order.Stage.CANCELLED]
    counts = {user_id: 0 for user_id in user_ids}
    rows = Order.objects.filter(deleted_at__isnull=True).exclude(stage__in=closed).filter(
        Q(agent_id__in=user_ids) | Q(logistician_id__in=user_ids)
    ).values_list("id", "agent_id", "logistician_id")
    seen = {user_id: set() for user_id in user_ids}
    for order_id, agent_id, logistician_id in rows:
        for person_id in {agent_id, logistician_id}:
            if person_id not in seen or order_id in seen[person_id]:
                continue
            seen[person_id].add(order_id)
            counts[person_id] += 1
    return counts


def staff_row(user, orders_in_progress=None):
    profile = getattr(user, "staff_profile", None)
    if orders_in_progress is None:
        orders_in_progress = open_order_counts([user.id]).get(user.id, 0)
    return {
        "id": user.id,
        "username": user.get_username(),
        "name": display_user(user),
        "first_name": user.first_name,
        "last_name": user.last_name,
        "is_active": user.is_active,
        "roles": [link.role for link in user.staff_roles.all()],
        "role_labels": [link.get_role_display() for link in user.staff_roles.all()],
        "region": profile.region if profile else "",
        "specialization": profile.specialization if profile else "",
        "phone": profile.phone if profile else "",
        "personnel_number": profile.personnel_number if profile else "",
        "orders_in_progress": orders_in_progress,
    }


def apply_roles(actor, user, roles):
    if not isinstance(roles, list) or not roles:
        raise ValidationError({"roles": "Укажите хотя бы одну роль."})
    unknown = [role for role in roles if role not in StaffRole.Code.values]
    if unknown:
        raise ValidationError({"roles": "Неизвестная роль."})
    if StaffRole.Code.SUPERADMIN in roles:
        require(actor, Cap.MANAGE_SUPERADMINS)
    user.staff_roles.all().delete()
    StaffRole.objects.bulk_create([StaffRole(user=user, role=role) for role in dict.fromkeys(roles)])
    if hasattr(user, "_crm_caps"):
        del user._crm_caps


class StaffListView(APIView):
    def get(self, request):
        require(
            request.user,
            Cap.SETTINGS,
            Cap.ASSIGN_AGENT,
            Cap.LOGISTICS,
            Cap.ORDERS_ALL,
            Cap.APPEALS_WRITE,
        )
        users = list(
            User.objects.filter(is_active=True)
            .select_related("staff_profile")
            .prefetch_related("staff_roles")
            .order_by("last_name", "first_name", "username")
        )
        if not (
            has(request.user, Cap.SETTINGS)
            or has(request.user, Cap.ASSIGN_AGENT)
            or has(request.user, Cap.LOGISTICS)
            or has(request.user, Cap.ORDERS_ALL)
        ):
            users = [user for user in users if user.pk == request.user.pk]
        counts = open_order_counts([user.id for user in users])
        return Response([staff_row(user, counts.get(user.id, 0)) for user in users])

    @transaction.atomic
    def post(self, request):
        require(request.user, Cap.SETTINGS)
        username = str(request.data.get("username", "")).strip()
        if not username:
            return Response({"detail": "Укажите имя пользователя."}, status=400)
        if User.objects.filter(username=username).exists():
            return Response({"detail": "Такое имя пользователя уже есть."}, status=400)
        user = User(
            username=username,
            first_name=str(request.data.get("first_name", "")).strip(),
            last_name=str(request.data.get("last_name", "")).strip(),
        )
        password = str(request.data.get("password") or "")
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save()
        apply_roles(request.user, user, request.data.get("roles"))
        user = User.objects.prefetch_related("staff_roles").get(pk=user.pk)
        return Response(staff_row(user), status=201)


class StaffDetailView(APIView):
    @transaction.atomic
    def patch(self, request, pk):
        require(request.user, Cap.SETTINGS)
        user = get_object_or_404(User.objects.select_for_update(), pk=pk)
        if has(user, Cap.MANAGE_SUPERADMINS):
            require(request.user, Cap.MANAGE_SUPERADMINS)
        if (user.is_staff or user.is_superuser) and ("is_active" in request.data or request.data.get("password")):
            raise PermissionDenied("Пароль и статус администратора Django меняются в админке Django.")
        if "first_name" in request.data:
            user.first_name = str(request.data.get("first_name", "")).strip()
        if "last_name" in request.data:
            user.last_name = str(request.data.get("last_name", "")).strip()
        if "is_active" in request.data:
            if user.pk == request.user.pk and not request.data.get("is_active"):
                return Response({"detail": "Нельзя отключить свою учётную запись."}, status=400)
            user.is_active = bool(request.data.get("is_active"))
        password = request.data.get("password")
        if password:
            user.set_password(str(password))
        user.save()
        if "roles" in request.data:
            apply_roles(request.user, user, request.data.get("roles"))
        profile_fields = ("region", "specialization", "phone", "personnel_number")
        if any(field in request.data for field in profile_fields):
            from .models import StaffProfile

            profile, _created = StaffProfile.objects.get_or_create(user=user)
            if "region" in request.data:
                profile.region = str(request.data.get("region") or "").strip()[:200]
            if "specialization" in request.data:
                profile.specialization = str(request.data.get("specialization") or "").strip()[:200]
            if "phone" in request.data:
                profile.phone = str(request.data.get("phone") or "").strip()[:64]
            if "personnel_number" in request.data:
                profile.personnel_number = str(request.data.get("personnel_number") or "").strip()[:32]
            profile.save()
        user = User.objects.select_related("staff_profile").prefetch_related("staff_roles").get(pk=user.pk)
        return Response(staff_row(user))


class MatchesView(APIView):
    def get(self, request):
        from .utils import normalize_phone

        require(
            request.user,
            Cap.APPEALS_WRITE,
            Cap.APPEALS_ALL,
            Cap.CONTACTS_WRITE,
            Cap.CONTACTS_ALL,
        )
        phone = normalize_phone(request.query_params.get("phone", ""))
        matches = find_phone_matches(phone)
        from .serializers import _visible_match_orders

        matches = _visible_match_orders(request.user, matches)
        if sees_all_customer_phones(request.user):
            return Response(matches)
        from .models import Contact as ContactModel

        hidden_appeal_ids = set(
            Appeal.objects.filter(phone_withheld=True, phone_normalized=phone).values_list("id", flat=True)
        )
        matches["appeals"] = [row for row in matches["appeals"] if row["id"] not in hidden_appeal_ids]
        hidden_contacts = ContactModel.objects.filter(phone_normalized=phone)
        hidden_contact_ids = {item.id for item in hidden_contacts if hides_contact_phone(request.user, item)}
        matches["contacts"] = [row for row in matches["contacts"] if row["id"] not in hidden_contact_ids]
        return Response(matches)


class DashboardView(APIView):
    def get(self, request):
        user = request.user
        now = timezone.now()
        today = timezone.localdate()
        expire_unaccepted()
        remind_unconfirmed_contractors()
        appeals = visible_appeals(user)
        orders = visible_orders(user)
        tasks = visible_tasks(user).filter(status=StaffTask.Status.OPEN)
        show_appeals = has(user, Cap.APPEALS_ALL) or has(user, Cap.APPEALS_POOL)
        show_orders = has(user, Cap.ORDERS_ALL) or has(user, Cap.ORDERS_OWN)
        payload = {
            "permissions_enforced": True,
            "appeals": {
                "new": appeals.filter(status=Appeal.Status.NEW).count(),
                "unassigned": appeals.filter(agent__isnull=True)
                .exclude(
                    status__in=[
                        Appeal.Status.REFUSED,
                        Appeal.Status.CANCELLED,
                        Appeal.Status.DUPLICATE,
                        Appeal.Status.ORDER_CREATED,
                    ]
                )
                .count(),
                "in_progress": appeals.filter(status=Appeal.Status.IN_PROGRESS).count(),
            }
            if show_appeals
            else None,
            "orders_by_stage": order_stage_board(user, orders) if show_orders else [],
            "tasks_open": tasks.count(),
            "tasks_overdue": tasks.filter(due_at__lt=now).count(),
            "sources": [
                {"id": row["source_id"], "name": row["source__name"], "count": row["count"]}
                for row in appeals.exclude(source=None)
                .values("source_id", "source__name")
                .annotate(count=Count("id"))
                .order_by("source__name")
            ]
            if show_appeals
            else [],
        }
        if has(user, Cap.LOGISTICS) or has(user, Cap.ORDERS_ALL) or has(user, Cap.ORDERS_OWN):
            assignments_today = Assignment.objects.filter(
                planned_start__date=today,
                order__deleted_at__isnull=True,
            ).exclude(status=Assignment.Status.CANCELLED)
            if not (has(user, Cap.LOGISTICS) or has(user, Cap.ORDERS_ALL)):
                assignments_today = assignments_today.filter(order__agent=user)
            payload["assignments_today"] = AssignmentSerializer(
                assignments_today.select_related("order", "vehicle", "crew", "assignee"),
                many=True,
                context={"request": request},
            ).data
        else:
            payload["assignments_today"] = []
        payload["overlap_count"] = count_conflicting_assignments() if has(user, Cap.LOGISTICS) else None
        if has(user, Cap.FINANCES):
            lines_total = Decimal("0")
            for line in OrderLine.objects.filter(order__deleted_at__isnull=True):
                lines_total += line.amount
            paid = (
                Payment.objects.filter(awaiting_provider=False, order__deleted_at__isnull=True).aggregate(
                    total=Sum("amount")
                )["total"]
                or Decimal("0")
            )
            cash_open = Payment.objects.filter(
                method=Payment.Method.CASH,
                reconciled=False,
                order__deleted_at__isnull=True,
            )
            bank_open = Payment.objects.filter(
                method__in=Payment.CASHLESS,
                awaiting_provider=False,
                reconciled=False,
                order__deleted_at__isnull=True,
            )
            payload["totals"] = {
                "lines_total": format_money(lines_total),
                "paid": format_money(paid),
                "remainder": format_money(lines_total - paid),
                "unreconciled_cash": format_money(cash_open.aggregate(total=Sum("amount"))["total"] or Decimal("0")),
                "unreconciled_cash_count": cash_open.count(),
                "unreconciled_cashless": format_money(bank_open.aggregate(total=Sum("amount"))["total"] or Decimal("0")),
                "unreconciled_cashless_count": bank_open.count(),
                "awaiting_provider_count": Payment.objects.filter(
                    awaiting_provider=True,
                    order__deleted_at__isnull=True,
                ).count(),
            }
        else:
            payload["totals"] = None
        if has(user, Cap.LOGISTICS):
            goods = Assignment.objects.filter(order=OuterRef("pk"), kind=Assignment.Kind.GOODS).exclude(
                status=Assignment.Status.CANCELLED
            )
            transport = Assignment.objects.filter(order=OuterRef("pk"), kind=Assignment.Kind.TRANSPORT).exclude(
                status=Assignment.Status.CANCELLED
            )
            pending = (
                Order.objects.filter(deleted_at__isnull=True).exclude(
                    stage__in=[Order.Stage.COMPLETED, Order.Stage.CANCELLED]
                )
                .annotate(has_goods=Exists(goods), has_transport=Exists(transport))
                .filter(Q(has_goods=False) | Q(has_transport=False))
                .order_by("-created_at")[:30]
            )
            payload["split_queue"] = [
                {
                    "id": item.id,
                    "number": item.number,
                    "needs_goods": not item.has_goods,
                    "needs_transport": not item.has_transport,
                }
                for item in pending
            ]
        else:
            payload["split_queue"] = []
        if has(user, Cap.ANNUL_ORDER):
            pending = Order.objects.filter(
                deleted_at__isnull=True,
                cancellation_state=Order.CancelRequest.PENDING,
            ).order_by("-cancellation_requested_at")[:20]
            payload["cancellation_requests"] = [
                {
                    "id": item.id,
                    "number": item.number,
                    "reason": item.cancellation_reason,
                    "requested_at": item.cancellation_requested_at,
                }
                for item in pending
            ]
        else:
            payload["cancellation_requests"] = []
        if has_director_access(user):
            changes = (
                OrderChangeRequest.objects.filter(
                    state=OrderChangeRequest.State.PENDING,
                    order__deleted_at__isnull=True,
                )
                .select_related("order", "author")
                .order_by("-created_at")[:20]
            )
            payload["change_requests"] = [
                {
                    "id": item.id,
                    "order_id": item.order_id,
                    "number": item.order.number,
                    "text": item.text,
                    "author_name": display_user(item.author),
                    "created_at": item.created_at,
                }
                for item in changes
            ]
        else:
            payload["change_requests"] = []
        if has_director_access(user):
            desk_orders, rating, average = director_desk()
            payload["desk_orders"] = desk_orders
            payload["agent_rating"] = rating
            payload["agent_rating_average"] = average
        recent = HistoryEntry.objects.select_related("actor").exclude(order__deleted_at__isnull=False)
        if not (has(user, Cap.REPORTS) or has(user, Cap.SETTINGS)):
            if has(user, Cap.APPEALS_ALL) and not has(user, Cap.ORDERS_ALL):
                recent = recent.filter(order__isnull=True)
            elif has(user, Cap.ORDERS_OWN) or has(user, Cap.APPEALS_POOL):
                recent = recent.filter(Q(order__agent=user) | Q(appeal__agent=user))
            else:
                recent = recent.none()
        if not has(user, Cap.FINANCES) and not has(user, Cap.OWN_PAYMENTS):
            recent = recent.exclude(entity_type="payment").exclude(
                field__in=["agreed_cost", "discount_amount", "settlement_status"]
            )
        payload["recent_changes"] = HistorySerializer(recent.order_by("-created_at", "-id")[:12], many=True).data
        return Response(payload)


class MenuCountsView(APIView):
    def get(self, request):
        user = request.user
        counts = {}
        if has_director_access(user):
            changes = OrderChangeRequest.objects.filter(
                state=OrderChangeRequest.State.PENDING,
                order__deleted_at__isnull=True,
            ).count()
            cancels = visible_orders(user).filter(cancellation_state=Order.CancelRequest.PENDING).count()
            counts["orders"] = changes + cancels
        if has(user, Cap.APPEALS_ALL):
            appeals = visible_appeals(user)
            counts["appeals"] = appeals.filter(status=Appeal.Status.NEW).count()
            counts["unassigned"] = appeals.filter(agent__isnull=True).exclude(
                status__in=[
                    Appeal.Status.REFUSED,
                    Appeal.Status.CANCELLED,
                    Appeal.Status.DUPLICATE,
                    Appeal.Status.ORDER_CREATED,
                ]
            ).count()
        if has(user, Cap.ASSIGN_AGENT) or has_director_access(user):
            counts["distribution"] = visible_appeals(user).filter(
                agent__isnull=True,
                status__in=[Appeal.Status.NEW, Appeal.Status.IN_PROGRESS],
            ).count()
        return Response({key: value for key, value in counts.items() if value})


class AutomationView(APIView):
    def get(self, request):
        require(request.user, Cap.SETTINGS)
        rows = AutomationSetting.objects.order_by("code")
        return Response(AutomationSettingSerializer(rows, many=True).data)

    def patch(self, request):
        require(request.user, Cap.SETTINGS)
        items = request.data.get("items")
        if not isinstance(items, list):
            return Response({"detail": "Ожидается список items."}, status=400)
        updated = []
        for item in items:
            code = str(item.get("code", "")).strip()
            setting = AutomationSetting.objects.filter(code=code).first()
            if setting is None:
                return Response({"detail": f"Неизвестная настройка: {code}"}, status=400)
            if "minutes" in item:
                minutes = item.get("minutes", None)
                if minutes == "" or minutes is None:
                    new_minutes = None
                else:
                    try:
                        new_minutes = int(minutes)
                    except (TypeError, ValueError):
                        return Response({"detail": "Минуты укажите целым числом или очистите поле."}, status=400)
                    if new_minutes < 1:
                        return Response(
                            {"detail": "Если срок нужен, укажите не меньше одной минуты. Пустое поле означает, что он не задан."},
                            status=400,
                        )
                old_minutes = "" if setting.minutes is None else str(setting.minutes)
                new_text = "" if new_minutes is None else str(new_minutes)
                if old_minutes != new_text:
                    setting.minutes = new_minutes
                    setting.save(update_fields=["minutes"])
                    log_change(
                        actor=request.user,
                        entity_type="automation",
                        entity_id=setting.code,
                        field=setting.code,
                        field_label=setting.title,
                        old_value=old_minutes or "не задан",
                        new_value=new_text or "не задан",
                    )
            hours = item.get("hours", None) if "hours" in item else setting.hours
            if "hours" not in item:
                updated.append(setting)
                continue
            if hours == "" or hours is None:
                new_hours = None
            else:
                try:
                    new_hours = int(hours)
                except (TypeError, ValueError):
                    return Response({"detail": "Часы укажите целым числом или очистите поле."}, status=400)
                if new_hours < 1:
                    return Response(
                        {"detail": "Если срок нужен, укажите не меньше одного часа. Пустое поле означает, что норматив не задан."},
                        status=400,
                    )
            old = "" if setting.hours is None else str(setting.hours)
            new = "" if new_hours is None else str(new_hours)
            if old != new:
                setting.hours = new_hours
                setting.save(update_fields=["hours"])
                log_change(
                    actor=request.user,
                    entity_type="automation",
                    entity_id=setting.code,
                    field=setting.code,
                    field_label=setting.title,
                    old_value=old or "не задан",
                    new_value=new or "не задан",
                )
            updated.append(setting)
        return Response(AutomationSettingSerializer(updated, many=True).data)


class HistoryView(APIView):
    def get(self, request):
        queryset = HistoryEntry.objects.select_related("actor", "appeal", "order", "order__appeal").exclude(
            order__deleted_at__isnull=False
        )
        order_id = request.query_params.get("order")
        appeal_id = request.query_params.get("appeal")
        if order_id:
            order_or_404(request.user, order_id)
            queryset = queryset.filter(order_id=order_id)
        elif appeal_id:
            appeal = visible_appeals(request.user).filter(pk=appeal_id).first()
            if appeal is None:
                raise NotFound("Обращение не найдено.")
            queryset = queryset.filter(appeal_id=appeal_id)
        elif not (has(request.user, Cap.REPORTS) or has(request.user, Cap.SETTINGS)):
            raise PermissionDenied("Общая история доступна директору и администратору-логисту.")
        return Response(HistorySerializer(queryset[:200], many=True).data)


class AppealViewSet(IdempotentCreateMixin, viewsets.ModelViewSet):
    serializer_class = AppealSerializer
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def perform_destroy(self, instance):
        if not has_director_access(self.request.user):
            raise PermissionDenied("Обращение скрывает директор.")
        instance.deleted_at = timezone.now()
        instance.deleted_by = self.request.user
        instance.save(update_fields=["deleted_at", "deleted_by", "updated_at"])
        log_change(
            actor=self.request.user,
            entity_type="appeal",
            entity_id=instance.id,
            field="deleted_at",
            field_label="Скрытие обращения",
            old_value="",
            new_value=instance.number,
            appeal=instance,
        )

    def get_object(self):
        try:
            return super().get_object()
        except Http404:
            raise NotFound("Обращение не найдено.")

    def get_queryset(self):
        expire_unaccepted()
        remind_unconfirmed_contractors()
        queryset = visible_appeals(self.request.user).select_related(
            "source", "agent", "dispatcher", "duplicate_of", "deal", "morgue", "burial_place"
        ).order_by("-created_at")
        status = self.request.query_params.get("status", "").strip()
        if status:
            queryset = queryset.filter(status=status)
        if self.request.query_params.get("unassigned") == "1":
            queryset = queryset.filter(agent__isnull=True).exclude(
                status__in=[
                    Appeal.Status.REFUSED,
                    Appeal.Status.CANCELLED,
                    Appeal.Status.DUPLICATE,
                    Appeal.Status.ORDER_CREATED,
                ]
            )
        query = self.request.query_params.get("q", "").strip()
        if query:
            from .utils import normalize_phone

            phone = normalize_phone(query)
            condition = (
                Q(number__icontains=query)
                | Q(person_name__icontains=query)
                | Q(phone__icontains=query)
                | Q(summary__icontains=query)
            )
            if phone:
                condition |= Q(phone_normalized__icontains=phone)
            queryset = queryset.filter(condition)
        return queryset

    def get_serializer_context(self):
        context = super().get_serializer_context()
        if self.action in {"retrieve", "create", "update", "partial_update"}:
            context["include_matches"] = True
        return context

    def perform_create(self, serializer):
        require(self.request.user, Cap.APPEALS_WRITE)
        extra = {}
        if has(self.request.user, Cap.APPEALS_POOL) and not has(self.request.user, Cap.APPEALS_ALL):
            extra["agent"] = self.request.user
        elif (
            has(self.request.user, Cap.ASSIGN_AGENT)
            and not has(self.request.user, Cap.SETTINGS)
            and not has(self.request.user, Cap.ORDERS_ALL)
        ):
            extra["dispatcher"] = self.request.user
        if "dispatcher" not in extra:
            assert_desk_dispatcher(serializer.validated_data.get("dispatcher"))
        appeal = serializer.save(number=next_number("appeal", "ОБР"), **extra)
        apply_declared_appeal_kind(appeal, self.request.user, self.request.data)
        if appeal.agent_id and appeal.assigned_at is None:
            stamp_assignment(appeal, None, self.request.user)
        open_lead(appeal, self.request.user)
        withhold_customer_phone(self.request.user, appeal=appeal)
        log_change(
            actor=self.request.user,
            entity_type="appeal",
            entity_id=appeal.id,
            field="created",
            field_label="Обращение",
            old_value="",
            new_value=appeal.number,
            appeal=appeal,
        )

    def perform_update(self, serializer):
        previous_agent_id = serializer.instance.agent_id
        new_agent = serializer.validated_data.get("agent", serializer.instance.agent)
        assert_can_edit_appeal(self.request.user, serializer.instance, new_agent)
        if "dispatcher" in serializer.validated_data:
            assert_desk_dispatcher(serializer.validated_data.get("dispatcher"))
        if hides_customer_phone(self.request.user, appeal=serializer.instance):
            serializer.validated_data.pop("phone", None)
        before = appeal_snapshot(serializer.instance)
        appeal = serializer.save()
        if appeal.recommender_id:
            appeal.source = source_named("Рекомендация")
            appeal.save(update_fields=["source", "updated_at"])
        from .services import mark_repeat

        mark_repeat(appeal)
        stamp_assignment(appeal, previous_agent_id, self.request.user)
        sync_deal_with_appeal_agent(appeal)
        withhold_customer_phone(self.request.user, appeal=appeal)
        log_diff(
            self.request.user,
            "appeal",
            appeal.id,
            before,
            appeal_snapshot(appeal),
            APPEAL_LABELS,
            appeal=appeal,
        )


class AppealCreateOrderView(APIView):
    def post(self, request, pk):
        appeal = visible_appeals(request.user).filter(pk=pk).first()
        if appeal is None:
            raise NotFound("Обращение не найдено.")
        if not (has(request.user, Cap.ORDERS_WRITE) or has(request.user, Cap.ORDER_INTAKE)):
            raise PermissionDenied("Создавать заказ может диспетчер, агент или администратор-логист.")
        if has(request.user, Cap.ORDERS_OWN) and not has(request.user, Cap.ORDERS_ALL):
            if appeal.agent_id != request.user.id:
                raise PermissionDenied("Заказ создаётся только из своего обращения.")

        def callback():
            mode = str(request.data.get("contact_mode", "none")).strip()
            deceased_name = str(request.data.get("deceased_name", "")).strip()
            customer = None
            new_name = ""
            new_phone = ""
            if mode == "existing":
                customer = get_object_or_404(Contact, pk=request.data.get("contact_id"))
            elif mode == "new":
                if not (appeal.person_name.strip() or appeal.phone.strip()):
                    return Response(
                        {"detail": "В обращении нет имени и телефона для нового контакта."},
                        status=400,
                    )
                new_name = appeal.person_name
                new_phone = appeal.phone
            elif mode != "none":
                return Response(
                    {"detail": "Укажите contact_mode: existing, new или none."},
                    status=400,
                )
            order = create_order(
                actor=request.user,
                appeal=appeal,
                agent=request.user
                if has(request.user, Cap.ORDERS_OWN) and not has(request.user, Cap.ORDERS_ALL)
                else appeal.agent,
                is_test=appeal.is_test,
                customer=customer,
                new_customer_name=new_name,
                new_customer_phone=new_phone,
                new_deceased_name=deceased_name,
            )
            if has(request.user, Cap.ORDER_INTAKE) and order.accepted_at is None:
                order.accepted_by = request.user
                order.accepted_at = timezone.now()
                order.save(update_fields=["accepted_by", "accepted_at", "updated_at"])
            detail = Order.objects.prefetch_related("order_contacts__contact").get(pk=order.pk)
            return Response(
                OrderDetailSerializer(detail, context={"request": request}).data,
                status=201,
            )

        return guarded(request, callback)


class ContactViewSet(IdempotentCreateMixin, viewsets.ModelViewSet):
    serializer_class = ContactSerializer
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        require(self.request.user, Cap.CONTACTS_ALL, Cap.CONTACTS_SCOPED)
        queryset = visible_contacts(self.request.user).select_related("company", "source").order_by("-created_at")
        query = self.request.query_params.get("q", "").strip()
        if query:
            from .utils import normalize_phone

            phone = normalize_phone(query)
            condition = (
                Q(full_name__icontains=query)
                | Q(phone__icontains=query)
                | Q(extra_contacts__icontains=query)
                | Q(company__name__icontains=query)
            )
            if phone:
                condition |= Q(phone_normalized__icontains=phone)
            queryset = queryset.filter(condition)
        return queryset

    def get_serializer_context(self):
        context = super().get_serializer_context()
        if self.action in {"retrieve", "update", "partial_update"}:
            context["detail"] = True
            context["include_matches"] = True
        if self.action == "create":
            context["include_matches"] = True
        return context

    def perform_create(self, serializer):
        require(self.request.user, Cap.CONTACTS_WRITE)
        serializer.save(created_by=self.request.user)

    def perform_update(self, serializer):
        require(self.request.user, Cap.CONTACTS_WRITE)
        if hides_contact_phone(self.request.user, serializer.instance):
            serializer.validated_data.pop("phone", None)
            serializer.validated_data.pop("extra_contacts", None)
        serializer.save()


class DeceasedViewSet(IdempotentCreateMixin, viewsets.ModelViewSet):
    serializer_class = DeceasedSerializer
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        queryset = visible_deceased(self.request.user).order_by("full_name")
        query = self.request.query_params.get("q", "").strip()
        if query:
            queryset = queryset.filter(full_name__icontains=query)
        return queryset

    def perform_create(self, serializer):
        require(self.request.user, Cap.ORDERS_WRITE, Cap.SETTINGS)
        serializer.save()

    def perform_update(self, serializer):
        require(self.request.user, Cap.ORDERS_WRITE, Cap.SETTINGS)
        serializer.save()


class OrderViewSet(IdempotentCreateMixin, viewsets.ModelViewSet):
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_object(self):
        try:
            order = super().get_object()
        except Http404:
            raise NotFound("Заказ не найден.")
        if agent_only(self.request.user) and order.stage in {Order.Stage.COMPLETED, Order.Stage.CANCELLED}:
            raise PermissionDenied("Заказ закрыт директором. Карточка для просмотра недоступна.")
        return order

    def get_queryset(self):
        require(self.request.user, Cap.ORDERS_ALL, Cap.ORDERS_OWN)
        queryset = visible_orders(self.request.user).select_related(
            "appeal",
            "deceased",
            "agent",
            "logistician",
            "direction",
            "morgue",
            "burial_place",
            "planned_place",
        ).prefetch_related(
            "order_contacts__contact",
            "lines__contractor",
            "lines__product",
            "assignments__assignee",
            "assignments__crew",
            "assignments__vehicle",
            "assignments__contractor",
            "assignments__place",
            "assignments__order",
            "payments__created_by",
            "payments__confirmed_by",
            "documents",
            "tasks__assignee",
            "tasks__appeal",
            "tasks__order",
        )
        stage = self.request.query_params.get("stage", "").strip()
        if stage:
            queryset = queryset.filter(stage=stage)
        if self.request.query_params.get("open") == "1":
            queryset = unfinished_orders(queryset)
        if self.request.query_params.get("unpaid") == "1":
            queryset = unpaid_orders(queryset)
        if self.request.query_params.get("handed") == "1":
            queryset = handed_to_contractor_orders(queryset)
        if self.request.query_params.get("transport") == "1":
            queryset = transport_assigned_orders(queryset)
        appeal = self.request.query_params.get("appeal", "").strip()
        if appeal:
            queryset = queryset.filter(appeal_id=appeal)
        agent = self.request.query_params.get("agent", "").strip()
        if agent:
            if not agent.isascii() or not agent.isdecimal():
                raise ValidationError({"agent": "Укажите номер агента."})
            queryset = queryset.filter(agent_id=int(agent))
        query = self.request.query_params.get("q", "").strip()
        if query:
            queryset = queryset.filter(
                Q(number__icontains=query)
                | Q(comment__icontains=query)
                | Q(order_contacts__contact__full_name__icontains=query)
                | Q(deceased__full_name__icontains=query)
            ).distinct()
        return queryset.order_by("-created_at")

    def get_serializer_class(self):
        if self.action in {"retrieve", "update", "partial_update"}:
            return OrderDetailSerializer
        return OrderSerializer

    def perform_create(self, serializer):
        user = self.request.user
        if not (has(user, Cap.ORDERS_WRITE) or has(user, Cap.ORDER_INTAKE)):
            raise PermissionDenied("Создавать заказ может диспетчер, агент или администратор-логист.")
        if has(user, Cap.ORDERS_OWN) and not has(user, Cap.ORDERS_ALL):
            order = serializer.save(agent=user)
        else:
            if serializer.validated_data.get("agent") is not None and not can_reassign_agent(user):
                raise PermissionDenied("Назначить агента может диспетчер или директор.")
            order = serializer.save()
            from .services import remember_company_handoff

            remember_company_handoff(order, user)
        if has(user, Cap.ORDER_INTAKE) and order.accepted_at is None:
            order.accepted_by = user
            order.accepted_at = timezone.now()
            order.save(update_fields=["accepted_by", "accepted_at", "updated_at"])

    def perform_destroy(self, instance):
        if not order_access(self.request.user, instance)["delete_order"]:
            raise PermissionDenied("Заказ удаляет директор.")
        instance.deleted_at = timezone.now()
        instance.deleted_by = self.request.user
        instance.save(update_fields=["deleted_at", "deleted_by", "updated_at"])
        Notification.objects.filter(order=instance).delete()
        log_change(
            actor=self.request.user,
            entity_type="order",
            entity_id=instance.id,
            field="deleted_at",
            field_label="Удаление заказа",
            old_value="",
            new_value=instance.number,
            appeal=instance.appeal,
            order=instance,
        )

    def perform_update(self, serializer):
        user = self.request.user
        order = serializer.instance
        access = order_access(user, order)
        attrs = serializer.validated_data
        if agent_only(user):
            assert_agent_supplements(order, attrs)
            serializer.save()
            return
        incoming_agent = attrs.get("agent", order.agent) if "agent" in attrs else order.agent
        incoming_agent_id = None if incoming_agent is None else incoming_agent.id
        changing_agent = "agent" in attrs and incoming_agent_id != order.agent_id
        only_agent = set(attrs) <= {"agent"}
        if has_director_access(user) and not has(user, Cap.ORDERS_WRITE):
            locked = ("stage", "discount_amount", "large_order", "settlement_status", "cancel_reason")
            for field in locked:
                if field in attrs and attrs[field] != getattr(order, field):
                    raise PermissionDenied(
                        "Скидку директор утверждает отдельно, этап закрывает кнопкой «Заказ выполнен»."
                    )
        if not access["edit_summary"]:
            if not (only_agent and "agent" in attrs and can_reassign_agent(user)):
                raise PermissionDenied("Заказ доступен только для просмотра.")
            previous_agent_id = order.agent_id
            order = serializer.save()
            if order.agent_id != previous_agent_id:
                bind_order_agent(order, previous_agent_id, user)
            withhold_customer_phone(user, order=order, appeal=order.appeal)
            return
        if changing_agent and not can_reassign_agent(user):
            raise PermissionDenied("Переназначить агента может диспетчер или директор.")
        if not access["edit_logistics"]:
            for field in ("logistician", "planned_place", "planned_start", "planned_end"):
                if field in attrs and attrs[field] != getattr(order, field):
                    raise PermissionDenied("Морг, даты и время меняет администратор-логист.")
        if "settlement_status" in attrs and attrs["settlement_status"] != order.settlement_status:
            raise PermissionDenied("Оплачено, частично и остаток считаются по составу и платежам.")
        if access["intake_only"]:
            locked = ("stage", "discount_amount", "large_order", "agreed_cost", "actual_start", "actual_end", "cancel_reason")
            for field in locked:
                if field in attrs and attrs[field] != getattr(order, field):
                    raise PermissionDenied("Диспетчер начинает карточку и не меняет этап, скидку и аннуляцию.")
        if attrs.get("stage") == Order.Stage.CANCELLED and order.stage != Order.Stage.CANCELLED:
            raise PermissionDenied("Аннулирует заказ директор. Остальные отправляют запрос с причиной.")
        if attrs.get("stage") == Order.Stage.PAID and order.settlement_status == Order.Settlement.OPEN:
            raise ValidationError("Статус «Оплачен» ставится, когда по заказу уже есть оплата.")
        if attrs.get("stage") in {Order.Stage.HANDED_TO_CONTRACTORS, Order.Stage.SUPPLIED} and not (
            has(user, Cap.LOGISTICS) or has(user, Cap.ORDERS_ALL)
        ):
            raise PermissionDenied("Передачу подрядчикам отмечает администратор-логист.")
        completing = attrs.get("stage") == Order.Stage.COMPLETED and order.stage != Order.Stage.COMPLETED
        if completing and not access["close_order"]:
            raise PermissionDenied("Выполненным заказ отмечает директор.")
        previous_agent_id = order.agent_id
        if not access["see_money"] and "agreed_cost" in attrs and attrs["agreed_cost"] != order.agreed_cost:
            raise PermissionDenied("Стоимость заказа вам недоступна.")
        order = serializer.save()
        if completing:
            notify(order.agent, order, f"{order.number}: заказ выполнен.")
        if order.agent_id != previous_agent_id:
            bind_order_agent(order, previous_agent_id, user)
        withhold_customer_phone(user, order=order, appeal=order.appeal)


class OrderChildMixin:
    parent_name = "order"

    def get_order(self):
        return order_or_404(self.request.user, self.kwargs["order_pk"])


class OrderContactListCreateView(OrderChildMixin, APIView):
    def get(self, request, order_pk):
        order = self.get_order()
        rows = order.order_contacts.select_related("contact")
        return Response(
            OrderContactSerializer(rows, many=True, context={"request": request, "order": order}).data
        )

    def post(self, request, order_pk):
        order = self.get_order()
        if not order_access(request.user, order)["edit_contacts"]:
            raise PermissionDenied("Контакты этого заказа менять нельзя.")

        def callback():
            serializer = OrderContactSerializer(
                data=request.data,
                context={"request": request, "order": order},
            )
            serializer.is_valid(raise_exception=True)
            link = serializer.save(order=order)
            log_change(
                actor=request.user,
                entity_type="order_contact",
                entity_id=link.id,
                field="contact",
                field_label="Контакт заказа",
                old_value="",
                new_value=f"{link.get_role_display()}: {link.contact.full_name or link.contact.phone}",
                order=order,
            )
            return Response(
                OrderContactSerializer(link, context={"request": request, "order": order}).data,
                status=201,
            )

        return guarded(request, callback)


class OrderContactDetailView(APIView):
    def patch(self, request, order_pk, pk):
        order = order_or_404(request.user, order_pk)
        if not order_access(request.user, order)["edit_contacts"]:
            raise PermissionDenied("Контакты этого заказа менять нельзя.")
        link = get_object_or_404(order.order_contacts.select_related("contact"), pk=pk)
        before = link.get_role_display()
        serializer = OrderContactSerializer(
            link,
            data=request.data,
            partial=True,
            context={"request": request, "order": order},
        )
        serializer.is_valid(raise_exception=True)
        link = serializer.save()
        log_change(
            actor=request.user,
            entity_type="order_contact",
            entity_id=link.id,
            field="role",
            field_label="Роль контакта",
            old_value=before,
            new_value=link.get_role_display(),
            order=order,
        )
        return Response(OrderContactSerializer(link, context={"request": request, "order": order}).data)


class ServiceCatalogView(APIView):
    def get(self, request):
        require(request.user, Cap.CATALOG_READ, Cap.DIRECTORIES_WRITE)
        return Response(service_catalog())


class OrderLineListCreateView(APIView):
    def get(self, request, order_pk):
        order = order_or_404(request.user, order_pk)
        rows = order.lines.select_related("product", "contractor")
        return Response(OrderLineSerializer(rows, many=True, context={"request": request}).data)

    def post(self, request, order_pk):
        order = order_or_404(request.user, order_pk)
        if agent_only(request.user):
            raise PermissionDenied(AGENT_ORDER_LOCKED)
        elif not order_access(request.user, order)["add_lines"]:
            raise PermissionDenied("Состав этого заказа менять нельзя.")
        else:
            data = request.data.copy()
            if data.get("quantity") in (None, ""):
                data["quantity"] = "1"
            product_id = data.get("product_id")
            if product_id not in (None, ""):
                from .models import Product

                product = Product.objects.filter(pk=product_id, is_hidden=False).first()
                if product is None:
                    raise ValidationError({"product_id": "Товар не найден в каталоге."})
                label, unit, price = catalog_line_price(product, data)
                if not has_director_access(request.user):
                    data["name"] = label
                    data["price"] = str(price)
                else:
                    if not str(data.get("name") or "").strip():
                        data["name"] = label
                    if data.get("price") in (None, ""):
                        data["price"] = str(price)
                if not str(data.get("unit") or "").strip():
                    data["unit"] = unit
            else:
                offer = service_offer(data.get("name"))
                if offer is not None:
                    data["name"] = offer["name"]
                    if offer.get("unit"):
                        data["unit"] = offer["unit"]
                    if not has_director_access(request.user) or data.get("price") in (None, ""):
                        data["price"] = offer["price"]
                elif not (has(request.user, Cap.LOGISTICS) or has_director_access(request.user)):
                    raise ValidationError({"product_id": "Позицию выбирают из каталога."})

        def callback():
            serializer = OrderLineSerializer(data=data, context={"request": request, "order": order})
            serializer.is_valid(raise_exception=True)
            line = serializer.save(order=order)
            refresh_settlement(order, actor=request.user)
            return Response(OrderLineSerializer(line, context={"request": request}).data, status=201)

        return guarded(request, callback)


class OrderLineDetailView(APIView):
    def patch(self, request, order_pk, pk):
        order = order_or_404(request.user, order_pk)
        access = order_access(request.user, order)
        delivery_only = set(request.data.keys()) <= {"delivery"}
        if not access["edit_lines"] and not (delivery_only and access["edit_logistics"]):
            raise PermissionDenied("Состав этого заказа менять нельзя.")
        line = get_object_or_404(order.lines, pk=pk)
        if "price" in request.data and not has_director_access(request.user):
            offer = service_offer(line.name)
            if offer is not None:
                try:
                    offered = Decimal(str(request.data.get("price")))
                except (InvalidOperation, ValueError):
                    offered = None
                if offered != Decimal(offer["price"]):
                    raise PermissionDenied("Цену меняет директор.")
        if "contractor_id" in request.data and not order_access(request.user, order)["edit_logistics"]:
            raise PermissionDenied("Подрядчика по позиции назначает администратор-логист.")
        serializer = OrderLineSerializer(
            line, data=request.data, partial=True, context={"request": request, "order": order}
        )
        serializer.is_valid(raise_exception=True)
        line = serializer.save()
        if not delivery_only:
            refresh_settlement(order, actor=request.user)
        return Response(OrderLineSerializer(line, context={"request": request}).data)

    def delete(self, request, order_pk, pk):
        order = order_or_404(request.user, order_pk)
        if not order_access(request.user, order)["add_lines"]:
            raise PermissionDenied("Состав этого заказа менять нельзя.")
        line = get_object_or_404(order.lines, pk=pk)
        label = f"{line.name} × {line.quantity}"
        line_id = line.id
        line.delete()
        refresh_settlement(order, actor=request.user)
        log_change(
            actor=request.user,
            entity_type="order_line",
            entity_id=line_id,
            field="deleted",
            field_label="Состав",
            old_value=label,
            new_value="удалено",
            order=order,
        )
        return Response(status=204)


class AssignmentListCreateView(APIView):
    def post(self, request, order_pk):
        order = order_or_404(request.user, order_pk)
        if not order_access(request.user, order)["edit_logistics"]:
            raise PermissionDenied("Задание логистики создаёт диспетчер или администратор-логист.")

        def callback():
            serializer = AssignmentSerializer(data=request.data, context={"request": request})
            serializer.is_valid(raise_exception=True)
            acknowledged = serializer.validated_data.pop("acknowledge_overlap", False)
            vehicle = serializer.validated_data.get("vehicle")
            crew = serializer.validated_data.get("crew")
            status = serializer.validated_data.get("status", Assignment.Status.PLANNED)
            conflicts = []
            if status != Assignment.Status.CANCELLED:
                conflicts = find_overlaps(
                    vehicle.id if vehicle else None,
                    crew.id if crew else None,
                    serializer.validated_data.get("planned_start"),
                    serializer.validated_data.get("planned_end"),
                )
            if conflicts and not acknowledged:
                return Response(
                    {"detail": "Есть пересечение по времени. Задание не создано.", "conflicts": conflicts},
                    status=409,
                )
            assignment = serializer.save(
                order=order,
                overlap_acknowledged=bool(conflicts and acknowledged),
            )
            log_change(
                actor=request.user,
                entity_type="assignment",
                entity_id=assignment.id,
                field="assignment",
                field_label="Задание",
                old_value="",
                new_value=assignment.work_type,
                order=order,
            )
            return Response(
                AssignmentSerializer(assignment, context={"request": request}).data,
                status=201,
            )

        return guarded(request, callback)


class AssignmentDetailView(APIView):
    def patch(self, request, pk):
        assignment = get_object_or_404(
            Assignment.objects.select_related("order", "vehicle", "crew"),
            pk=pk,
        )
        order_or_404(request.user, assignment.order_id)
        if not order_access(request.user, assignment.order)["edit_logistics"]:
            raise PermissionDenied("Задание логистики меняет администратор-логист.")
        serializer = AssignmentSerializer(
            assignment,
            data=request.data,
            partial=True,
            context={"request": request},
        )
        serializer.is_valid(raise_exception=True)
        acknowledged = serializer.validated_data.pop("acknowledge_overlap", False)
        vehicle = serializer.validated_data.get("vehicle", assignment.vehicle)
        crew = serializer.validated_data.get("crew", assignment.crew)
        start = serializer.validated_data.get("planned_start", assignment.planned_start)
        end = serializer.validated_data.get("planned_end", assignment.planned_end)
        status = serializer.validated_data.get("status", assignment.status)
        conflicts = []
        if status != Assignment.Status.CANCELLED:
            conflicts = find_overlaps(
                vehicle.id if vehicle else None,
                crew.id if crew else None,
                start,
                end,
                exclude_id=assignment.id,
            )
        if conflicts and not acknowledged:
            return Response(
                {"detail": "Есть пересечение по времени. Задание не изменено.", "conflicts": conflicts},
                status=409,
            )
        assignment = serializer.save(overlap_acknowledged=bool(conflicts and acknowledged))
        return Response(AssignmentSerializer(assignment, context={"request": request}).data)


def assert_payment_access(user, order, data, creating):
    if not creating and agent_only(user):
        raise PermissionDenied("Прикреплённый чек агент не меняет.")
    if not sees_order_money(user, order):
        raise NotFound("Заказ не найден.")
    access = order_access(user, order)
    confirm = str(data.get("confirm_status") or "")
    if creating and not access["record_payment"]:
        raise PermissionDenied("Вносить оплату по этому заказу нельзя.")
    if confirm == Payment.Confirm.CONFIRMED and not access["confirm_payment"]:
        raise PermissionDenied("Подтверждает оплату директор.")
    if not creating and not access["confirm_payment"] and not access["record_payment"]:
        raise PermissionDenied("Оплату менять нельзя.")


class PaymentListCreateView(APIView):
    def post(self, request, order_pk):
        order = order_or_404(request.user, order_pk)
        assert_payment_access(request.user, order, request.data, creating=True)
        stage_before = order.stage

        def callback():
            serializer = PaymentSerializer(data=request.data, context={"request": request, "order": order})
            serializer.is_valid(raise_exception=True)
            payment = serializer.save(order=order)
            refresh_settlement(order, actor=request.user)
            order.refresh_from_db()
            paid_step = stage_before == Order.Stage.IN_WORK and order.stage == Order.Stage.PAID
            if order.stage != stage_before and not paid_step:
                raise RuntimeError("Оплата не должна менять этап заказа.")
            return Response(PaymentSerializer(payment, context={"request": request}).data, status=201)

        return guarded(request, callback)


class PaymentDetailView(APIView):
    def patch(self, request, order_pk, pk):
        order = order_or_404(request.user, order_pk)
        assert_payment_access(request.user, order, request.data, creating=False)
        payment = get_object_or_404(order.payments, pk=pk)
        stage_before = order.stage
        serializer = PaymentSerializer(
            payment,
            data=request.data,
            partial=True,
            context={"request": request, "order": order},
        )
        serializer.is_valid(raise_exception=True)
        payment = serializer.save()
        refresh_settlement(order, actor=request.user)
        order.refresh_from_db()
        paid_step = stage_before == Order.Stage.IN_WORK and order.stage == Order.Stage.PAID
        if order.stage != stage_before and not paid_step:
            return Response(
                {"detail": "Оплата не должна менять этап заказа. Сохранение остановлено."},
                status=500,
            )
        return Response(PaymentSerializer(payment, context={"request": request}).data)


class DocumentListCreateView(APIView):
    def post(self, request, order_pk):
        order = order_or_404(request.user, order_pk)
        if agent_only(request.user):
            raise PermissionDenied("Правку по заказу агент отправляет запросом директору.")
        if not order_access(request.user, order)["edit_documents"]:
            raise PermissionDenied("Документы этого заказа добавляет ответственный агент или администратор-логист.")

        def callback():
            serializer = DocumentSerializer(data=request.data, context={"request": request, "order": order})
            serializer.is_valid(raise_exception=True)
            document = serializer.save(order=order)
            log_change(
                actor=request.user,
                entity_type="document",
                entity_id=document.id,
                field="document",
                field_label="Документ",
                old_value="",
                new_value=f"{document.doc_type}, версия {document.version}",
                order=order,
            )
            return Response(DocumentSerializer(document, context={"request": request}).data, status=201)

        return guarded(request, callback)


class DocumentDetailView(APIView):
    def patch(self, request, order_pk, pk):
        order = order_or_404(request.user, order_pk)
        if not order_access(request.user, order)["edit_documents"]:
            raise PermissionDenied("Документ этого заказа менять нельзя.")
        document = get_object_or_404(order.documents, pk=pk)
        before = document.get_approval_status_display()
        serializer = DocumentSerializer(
            document,
            data=request.data,
            partial=True,
            context={"request": request, "order": order},
        )
        serializer.is_valid(raise_exception=True)
        document = serializer.save()
        log_change(
            actor=request.user,
            entity_type="document",
            entity_id=document.id,
            field="approval_status",
            field_label="Согласование документа",
            old_value=before,
            new_value=document.get_approval_status_display(),
            order=order,
        )
        return Response(DocumentSerializer(document, context={"request": request}).data)


class DocumentFileView(APIView):
    def get(self, request, pk):
        document = get_object_or_404(Document.objects.select_related("order"), pk=pk)
        order_or_404(request.user, document.order_id)
        if not document.file:
            return Response(status=404)
        return FileResponse(document.file.open("rb"), as_attachment=False, filename=document.file.name.rsplit("/", 1)[-1])


class PaymentFileView(APIView):
    def get(self, request, pk):
        payment = get_object_or_404(Payment.objects.select_related("order"), pk=pk)
        if not sees_order_money(request.user, payment.order):
            raise NotFound("Файл не найден.")
        if not payment.confirmation_file:
            return Response(status=404)
        name = payment.confirmation_file.name.rsplit("/", 1)[-1]
        return FileResponse(payment.confirmation_file.open("rb"), as_attachment=False, filename=name)


class TaskViewSet(IdempotentCreateMixin, viewsets.ModelViewSet):
    serializer_class = TaskSerializer
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        queryset = visible_tasks(self.request.user).select_related("assignee", "appeal", "order").order_by(
            "status", "due_at", "-id"
        )
        status = self.request.query_params.get("status", "").strip()
        if status:
            queryset = queryset.filter(status=status)
        if self.request.query_params.get("overdue") == "1":
            queryset = queryset.filter(status=StaffTask.Status.OPEN, due_at__lt=timezone.now())
        assignee = self.request.query_params.get("assignee", "").strip()
        if assignee:
            queryset = queryset.filter(assignee_id=assignee)
        appeal = self.request.query_params.get("appeal", "").strip()
        if appeal:
            queryset = queryset.filter(appeal_id=appeal)
        order = self.request.query_params.get("order", "").strip()
        if order:
            queryset = queryset.filter(order_id=order)
        return queryset

    def perform_create(self, serializer):
        user = self.request.user
        kind = serializer.validated_data.get("kind", StaffTask.Kind.OTHER)
        if has(user, Cap.SETTINGS) or has(user, Cap.LOGISTICS):
            serializer.save()
            return
        if has(user, Cap.TASKS_CALLBACK) and kind == StaffTask.Kind.CALLBACK:
            serializer.save()
            return
        raise PermissionDenied("Можно создать только задачу «Перезвонить».")

    def perform_update(self, serializer):
        user = self.request.user
        if has(user, Cap.SETTINGS) or has(user, Cap.LOGISTICS) or has(user, Cap.TASKS_CALLBACK):
            serializer.save()
            return
        if has(user, Cap.APPEALS_WRITE) and set(serializer.validated_data) <= {"status"}:
            serializer.save()
            return
        raise PermissionDenied("Эту задачу менять нельзя.")


class LogisticsView(APIView):
    def get(self, request):
        if not (has(request.user, Cap.LOGISTICS) or has_director_access(request.user)):
            raise PermissionDenied("Логистику ведёт администратор-логист.")
        remind_unconfirmed_contractors()
        today = timezone.localdate()
        try:
            start = datetime.strptime(request.query_params.get("from", ""), "%Y-%m-%d").date()
        except ValueError:
            start = today
        try:
            end = datetime.strptime(request.query_params.get("to", ""), "%Y-%m-%d").date()
        except ValueError:
            end = start + timedelta(days=7)
        if end <= start:
            end = start + timedelta(days=7)
        scheduled = (
            Assignment.objects.filter(
                planned_start__date__gte=start,
                planned_start__date__lt=end,
                order__deleted_at__isnull=True,
            )
            .select_related("order", "vehicle", "crew", "contractor", "place", "assignee")
            .order_by("planned_start", "id")
        )
        unscheduled = (
            Assignment.objects.filter(planned_start__isnull=True, order__deleted_at__isnull=True)
            .exclude(status=Assignment.Status.CANCELLED)
            .select_related("order", "vehicle", "crew", "assignee")
            .order_by("-id")[:50]
        )
        return Response(
            {
                "from": start.isoformat(),
                "to": end.isoformat(),
                "assignments": AssignmentSerializer(scheduled, many=True, context={"request": request}).data,
                "unscheduled": AssignmentSerializer(unscheduled, many=True, context={"request": request}).data,
                "vehicles": [{"id": item.id, "name": item.name, "plate": item.plate} for item in Vehicle.objects.all()],
                "crews": [{"id": item.id, "name": item.name} for item in Crew.objects.all()],
                "desk": {
                    "accept_limit_minutes": contractor_accept_minutes(),
                    "new_orders": new_logistics_orders(),
                    "control": AssignmentSerializer(
                        Assignment.objects.filter(
                            kind__in=[Assignment.Kind.GOODS, Assignment.Kind.TRANSPORT]
                        )
                        .exclude(status=Assignment.Status.CANCELLED)
                        .filter(order__deleted_at__isnull=True)
                        .exclude(order__stage__in=[Order.Stage.COMPLETED, Order.Stage.CANCELLED])
                        .select_related("order", "vehicle", "crew", "contractor", "place", "assignee")
                        .order_by("-sent_at", "-id")[:80],
                        many=True,
                        context={"request": request},
                    ).data,
                },
            }
        )


class DistributionView(APIView):
    def get(self, request):
        if not (has(request.user, Cap.ASSIGN_AGENT) or has_director_access(request.user)):
            raise PermissionDenied("Распределение ведёт диспетчер.")
        expire_unaccepted()
        remind_unconfirmed_contractors()
        queue = (
            visible_appeals(request.user)
            .filter(agent__isnull=True, status__in=[Appeal.Status.NEW, Appeal.Status.IN_PROGRESS])
            .select_related("source", "dispatcher")
            .order_by("created_at", "id")
        )
        agents = (
            User.objects.filter(is_active=True, staff_roles__role=StaffRole.Code.AGENT)
            .select_related("staff_profile")
            .distinct()
            .order_by("last_name", "first_name", "username")
        )
        rows = []
        for agent in agents:
            profile = getattr(agent, "staff_profile", None)
            open_orders = (
                Order.objects.filter(agent=agent, deleted_at__isnull=True)
                .exclude(stage__in=[Order.Stage.COMPLETED, Order.Stage.CANCELLED])
                .count()
            )
            open_appeals = Appeal.objects.filter(
                agent=agent,
                status__in=[Appeal.Status.NEW, Appeal.Status.IN_PROGRESS],
            ).count()
            rows.append(
                {
                    "id": agent.id,
                    "name": display_user(agent),
                    "region": profile.region if profile else "",
                    "specialization": profile.specialization if profile else "",
                    "open_orders": open_orders,
                    "open_appeals": open_appeals,
                }
            )
        rows.sort(key=lambda item: (item["open_appeals"], item["open_orders"], item["name"]))
        return Response(
            {
                "queue": AppealSerializer(queue, many=True, context={"request": request}).data,
                "agents": rows,
            }
        )


class AppealWillCallView(APIView):
    def post(self, request, pk):
        appeal = visible_appeals(request.user).filter(pk=pk).first()
        if appeal is None:
            raise NotFound("Обращение не найдено.")
        mark_will_call(request.user, appeal=appeal)
        appeal.refresh_from_db()
        return Response(AppealSerializer(appeal, context={"request": request}).data)


class OrderWillCallView(APIView):
    def post(self, request, pk):
        order = order_or_404(request.user, pk)
        if order.appeal_id:
            mark_will_call(request.user, appeal=order.appeal, order=order)
        else:
            mark_will_call(request.user, order=order)
        order = Order.objects.select_related("appeal").get(pk=order.pk)
        return Response(OrderSerializer(order, context={"request": request}).data)


class CallsView(APIView):
    def get(self, request):
        require(request.user, Cap.CALLS, Cap.REPORTS)
        journal = Call.objects.select_related("source", "contact", "appeal", "created_by").order_by(
            "-started_at", "-id"
        )
        direction = request.query_params.get("direction", "").strip()
        if direction:
            journal = journal.filter(direction=direction)
        return Response(
            {
                "telephony_connected": False,
                "queue": [],
                "callback_requests": callback_requests(),
                "journal": CallSerializer(journal[:80], many=True, context={"request": request}).data,
            }
        )

    def post(self, request):
        require(request.user, Cap.CALLS)

        def callback():
            serializer = CallSerializer(data=request.data, context={"request": request})
            serializer.is_valid(raise_exception=True)
            call = record_call(serializer.validated_data, request.user)
            call = Call.objects.select_related("source", "contact", "appeal", "created_by").get(pk=call.pk)
            return Response(CallSerializer(call, context={"request": request}).data, status=201)

        return guarded(request, callback)


class FeedbackView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        place = "chat" if request.data.get("place") == "chat" else "form"
        appeal = submit_feedback(
            person_name=request.data.get("person_name"),
            phone=request.data.get("phone"),
            body=request.data.get("body"),
            reply_by=request.data.get("reply_by"),
            place=place,
        )
        return Response(feedback_payload(appeal), status=201)


class FeedbackThreadView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get_appeal(self, token):
        appeal = Appeal.all_objects.filter(reply_token=token).first()
        if appeal is None:
            raise NotFound("Переписка не найдена.")
        return appeal

    def get(self, request, token):
        return Response(feedback_payload(self.get_appeal(token)))

    def post(self, request, token):
        appeal = self.get_appeal(token)
        add_client_message(appeal, request.data.get("text"))
        appeal.refresh_from_db()
        return Response(feedback_payload(appeal), status=201)


def _webhook_secret_ok(expected, got):
    import hmac

    expected = (expected or "").strip().encode()
    if not expected:
        return True
    return hmac.compare_digest(expected, (got or "").encode())


class TelegramWebhookView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        if not _webhook_secret_ok(settings.TELEGRAM_WEBHOOK_SECRET, request.headers.get("X-Telegram-Bot-Api-Secret-Token")):
            raise PermissionDenied("Секрет Telegram не совпал.")
        accept_telegram_update(request.data)
        return Response({"ok": True})


class MaxWebhookView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        if not _webhook_secret_ok(settings.MAX_WEBHOOK_SECRET, request.headers.get("X-Max-Bot-Api-Secret")):
            raise PermissionDenied("Секрет MAX не совпал.")
        accept_max_update(request.data)
        return Response({"ok": True})


class MessageListView(APIView):
    def get(self, request):
        require(request.user, Cap.APPEALS_ALL)
        messenger = str(request.query_params.get("messenger") or "").strip()
        if messenger not in {"site", "max", "telegram"}:
            messenger = ""
        return Response({"channels": channel_status(), "threads": message_threads(messenger)})


class AppealMessageCreateView(APIView):
    def get(self, request, pk):
        require(request.user, Cap.APPEALS_ALL)
        appeal = visible_appeals(request.user).filter(pk=pk).first()
        if appeal is None:
            raise NotFound("Обращение не найдено.")
        return Response(feedback_payload(appeal, staff=True))

    def post(self, request, pk):
        require(request.user, Cap.APPEALS_WRITE, Cap.APPEALS_ALL)
        if not has(request.user, Cap.APPEALS_ALL):
            raise PermissionDenied("Сообщения с формы отвечает диспетчер или директор.")
        appeal = visible_appeals(request.user).filter(pk=pk).first()
        if appeal is None:
            raise NotFound("Обращение не найдено.")

        def callback():
            add_client_message(appeal, request.data.get("text"), author=request.user)
            appeal.refresh_from_db()
            return Response(feedback_payload(appeal, staff=True), status=201)

        return guarded(request, callback)


class CallFileView(APIView):
    def get(self, request, pk):
        require(request.user, Cap.CALLS, Cap.REPORTS)
        call = get_object_or_404(Call, pk=pk)
        if not call.recording:
            return Response(status=404)
        name = call.recording.name.rsplit("/", 1)[-1]
        return FileResponse(call.recording.open("rb"), as_attachment=False, filename=name)


class CompanyViewSet(IdempotentCreateMixin, viewsets.ModelViewSet):
    serializer_class = CompanySerializer
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        require(self.request.user, Cap.CONTACTS_ALL, Cap.CONTACTS_SCOPED)
        queryset = visible_companies(self.request.user).select_related("source").order_by("name")
        query = self.request.query_params.get("q", "").strip()
        if query:
            queryset = queryset.filter(Q(name__icontains=query) | Q(phone__icontains=query) | Q(note__icontains=query))
        return queryset

    def get_serializer_context(self):
        context = super().get_serializer_context()
        if self.action in {"retrieve", "update", "partial_update"}:
            context["detail"] = True
        return context

    def perform_create(self, serializer):
        require(self.request.user, Cap.CONTACTS_WRITE)
        serializer.save(created_by=self.request.user)

    def perform_update(self, serializer):
        require(self.request.user, Cap.CONTACTS_WRITE)
        company = serializer.instance
        if not visible_companies(self.request.user).filter(pk=company.pk).exists():
            raise NotFound("Компания не найдена.")
        serializer.save()


class FunnelViewSet(IdempotentCreateMixin, viewsets.ModelViewSet):
    serializer_class = FunnelSerializer
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        require(self.request.user, Cap.APPEALS_ALL, Cap.APPEALS_POOL)
        return Funnel.objects.select_related("source").order_by("-is_default", "name")

    def perform_create(self, serializer):
        require(self.request.user, Cap.APPEALS_WRITE, Cap.SETTINGS)
        serializer.save()

    def perform_update(self, serializer):
        require(self.request.user, Cap.APPEALS_WRITE, Cap.SETTINGS)
        serializer.save()


class DealViewSet(IdempotentCreateMixin, viewsets.ModelViewSet):
    serializer_class = DealSerializer
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_object(self):
        try:
            return super().get_object()
        except Http404:
            raise NotFound("Сделка не найдена.")

    def get_queryset(self):
        require(self.request.user, Cap.APPEALS_ALL, Cap.APPEALS_POOL)
        queryset = visible_deals(self.request.user).select_related(
            "funnel", "contact", "company", "source", "appeal", "agent"
        )
        funnel = self.request.query_params.get("funnel", "").strip()
        if funnel:
            queryset = queryset.filter(funnel_id=funnel)
        stage = self.request.query_params.get("stage", "").strip()
        if stage:
            queryset = queryset.filter(stage=stage)
        return queryset.order_by("-created_at")

    def perform_create(self, serializer):
        user = self.request.user
        require(user, Cap.APPEALS_WRITE)
        appeal = serializer.validated_data.get("appeal")
        if appeal is not None and not visible_appeals(user).filter(pk=appeal.pk).exists():
            raise PermissionDenied("Это обращение недоступно.")
        agent = serializer.validated_data.get("agent")
        if has(user, Cap.APPEALS_POOL) and not has(user, Cap.APPEALS_ALL):
            if agent is not None and agent.id != user.id:
                raise PermissionDenied("Агент может назначить сделку только себе.")
            agent = user
        source = serializer.validated_data.get("source") or (appeal.source if appeal else None)
        funnel = serializer.validated_data.get("funnel") or funnel_for_source(source)
        if funnel is None:
            raise ValidationError("Нет воронки. Создайте общую или воронку сайта.")
        stage = serializer.validated_data.get("stage", Deal.Stage.NEW)
        if stage == Deal.Stage.HANDED and agent is None:
            raise ValidationError({"agent_id": "Укажите агента, которому передана сделка."})
        serializer.save(
            number=next_number("deal", "СДЕЛ"),
            funnel=funnel,
            source=source,
            agent=agent,
            created_by=user,
        )

    def perform_update(self, serializer):
        user = self.request.user
        require(user, Cap.APPEALS_WRITE)
        deal = serializer.instance
        if not visible_deals(user).filter(pk=deal.pk).exists():
            raise NotFound("Сделка не найдена.")
        agent = serializer.validated_data.get("agent", deal.agent)
        if has(user, Cap.APPEALS_POOL) and not has(user, Cap.APPEALS_ALL):
            if deal.agent_id != user.id:
                raise PermissionDenied("Агенту видны только свои сделки.")
            if getattr(agent, "id", agent) != user.id:
                raise PermissionDenied("Агент не снимает сделку с себя и не передаёт её другому.")
        serializer.save()


class OrderApprovalView(APIView):
    def post(self, request, pk):
        order = order_or_404(request.user, pk)
        if not order_access(request.user, order)["decide_approval"]:
            raise PermissionDenied("Скидку и крупный заказ утверждает директор или администратор-логист.")
        decision = str(request.data.get("decision") or "")
        if decision not in {Order.Approval.APPROVED, Order.Approval.REJECTED}:
            return Response({"detail": "Укажите решение: approved или rejected."}, status=400)
        if order.approval_state == Order.Approval.NONE:
            return Response(
                {"detail": "Утверждение не требуется: нет скидки и пометки «крупный заказ». Порог суммы не задан."},
                status=400,
            )
        stage = order.stage
        settlement = order.settlement_status
        old = order.get_approval_state_display()
        order.approval_state = decision
        order.approval_note = str(request.data.get("note") or "")[:1000]
        order.approved_by = request.user
        order.approved_at = timezone.now()
        order.save(
            update_fields=["approval_state", "approval_note", "approved_by", "approved_at", "updated_at"]
        )
        order.refresh_from_db()
        if order.stage != stage or order.settlement_status != settlement:
            return Response({"detail": "Утверждение не должно менять этап или статус расчётов."}, status=500)
        log_change(
            actor=request.user,
            entity_type="order",
            entity_id=order.id,
            field="approval_state",
            field_label="Утверждение",
            old_value=old,
            new_value=order.get_approval_state_display(),
            appeal=order.appeal,
            order=order,
        )
        detail = Order.objects.prefetch_related(
            "order_contacts__contact",
            "lines",
            "assignments",
            "payments",
            "documents",
            "tasks",
        ).get(pk=order.pk)
        return Response(OrderDetailSerializer(detail, context={"request": request}).data)


def fresh_assignment(assignment, request):
    assignment = Assignment.objects.select_related(
        "order", "assignee", "crew", "vehicle", "contractor", "place"
    ).get(pk=assignment.pk)
    return Response(AssignmentSerializer(assignment, context={"request": request}).data)


class OrderHandoffView(APIView):
    def post(self, request, pk):
        order = order_or_404(request.user, pk)
        if not order_access(request.user, order)["handoff"]:
            raise PermissionDenied("Передачу подрядчику делает директор или администратор-логист.")
        assignment = handoff_assignment(
            order,
            str(request.data.get("target") or ""),
            str(request.data.get("contractor_code") or ""),
            request.user,
        )
        return fresh_assignment(assignment, request)


class OrderContractorDecisionView(APIView):
    def post(self, request, pk):
        order = order_or_404(request.user, pk)
        if not order_access(request.user, order)["handoff"]:
            raise PermissionDenied("Статус подрядчика отмечает директор или администратор-логист.")
        assignment = record_contractor_decision(
            order,
            str(request.data.get("kind") or ""),
            str(request.data.get("decision") or ""),
            request.user,
        )
        return fresh_assignment(assignment, request)


class OrderMilestoneView(APIView):
    def post(self, request, pk):
        order = order_or_404(request.user, pk)
        if not order_access(request.user, order)["handoff"]:
            raise PermissionDenied("Статус подрядчика отмечает директор или администратор-логист.")
        status = str(request.data.get("status") or "")
        kind_by_status = {
            Assignment.Status.GOODS_DELIVERED: Assignment.Kind.GOODS,
            Assignment.Status.TRANSPORT_ASSIGNED: Assignment.Kind.TRANSPORT,
        }
        kind = kind_by_status.get(status)
        if kind is None:
            return Response(
                {"detail": "Укажите статус: товар доставлен или транспорт назначен."},
                status=400,
            )
        assignment = (
            Assignment.objects.filter(order=order, kind=kind)
            .exclude(status=Assignment.Status.CANCELLED)
            .select_related("contractor")
            .first()
        )
        if assignment is None:
            return Response({"detail": "Сначала передайте эту часть заказа подрядчику."}, status=400)
        old = assignment.get_status_display()
        assignment.status = status
        assignment.save(update_fields=["status", "updated_at"])
        label = assignment.get_status_display()
        notify(order.agent, order, f"{order.number}: {label}.")
        log_change(
            actor=request.user,
            entity_type="assignment",
            entity_id=assignment.id,
            field="status",
            field_label="Статус подрядчика",
            old_value=old,
            new_value=label,
            order=order,
        )
        note_contractor_progress(order, request.user)
        assignment = Assignment.objects.select_related(
            "order", "assignee", "crew", "vehicle", "contractor", "place"
        ).get(pk=assignment.pk)
        return Response(AssignmentSerializer(assignment, context={"request": request}).data)


class OrderCloseView(APIView):
    def post(self, request, pk):
        order = order_or_404(request.user, pk)
        if not order_access(request.user, order)["close_order"]:
            raise PermissionDenied("Заказ закрывает директор.")
        if order.stage != Order.Stage.COMPLETED:
            old = order_stage_label(order)
            order.stage = Order.Stage.COMPLETED
            order.save(update_fields=["stage", "updated_at"])
            log_change(
                actor=request.user,
                entity_type="order",
                entity_id=order.id,
                field="stage",
                field_label="Этап",
                old_value=old,
                new_value=order_stage_label(order),
                appeal=order.appeal,
                order=order,
            )
            notify(order.agent, order, f"{order.number}: заказ выполнен.")
        detail = Order.objects.prefetch_related(
            "order_contacts__contact",
            "lines",
            "assignments",
            "payments",
            "documents",
            "tasks",
        ).get(pk=order.pk)
        return Response(OrderDetailSerializer(detail, context={"request": request}).data)


class OrderFinishView(APIView):
    def post(self, request, pk):
        order = order_or_404(request.user, pk)
        access = order_access(request.user, order)
        if not access["finish_checkout"]:
            raise PermissionDenied("Оформить заказ может тот, кто его заполняет.")
        if order.checked_out:
            raise ValidationError("Заказ уже оформлен.")
        order.checked_out = True
        order.editing_open = False
        order.save(update_fields=["checked_out", "editing_open", "updated_at"])
        log_change(
            actor=request.user,
            entity_type="order",
            entity_id=order.id,
            field="checked_out",
            field_label="Оформление заказа",
            old_value="черновик",
            new_value="оформлен",
            appeal=order.appeal,
            order=order,
        )
        return Response(order_detail_payload(request, order))


class OrderEditingView(APIView):
    def post(self, request, pk):
        order = order_or_404(request.user, pk)
        if not has_director_access(request.user):
            raise PermissionDenied("Открывает заказ для правки директор.")
        opening = bool(request.data.get("open"))
        if opening and not order.checked_out:
            raise ValidationError("Сначала нажмите «Оформить заказ».")
        if order.editing_open == opening:
            return Response(order_detail_payload(request, order))
        order.editing_open = opening
        order.save(update_fields=["editing_open", "updated_at"])
        log_change(
            actor=request.user,
            entity_type="order",
            entity_id=order.id,
            field="editing_open",
            field_label="Редактирование заказа",
            old_value="закрыто" if opening else "открыто",
            new_value="открыто" if opening else "закрыто",
            appeal=order.appeal,
            order=order,
        )
        return Response(order_detail_payload(request, order))


class OrderCheckoutView(APIView):
    def get(self, request):
        require(request.user, Cap.ORDERS_OWN, Cap.ORDERS_ALL, Cap.ORDER_INTAKE)
        morgues = Place.objects.filter(is_morgue=True).order_by("name")
        cemeteries = Place.objects.filter(is_cemetery=True).order_by("name")
        return Response(
            {
                "morgues": [{"id": row.id, "name": row.name, "address": row.address} for row in morgues],
                "cemeteries": [{"id": row.id, "name": row.name, "address": row.address} for row in cemeteries],
            }
        )

    def post(self, request):
        if not agent_only(request.user):
            raise PermissionDenied("Оформление из корзины доступно агенту.")

        def callback():
            order = submit_agent_checkout(request.user, request.data)
            return Response(order_detail_payload(request, order), status=201)

        return guarded(request, callback)


def customer_copy_payload(request, order):
    link = order.order_contacts.filter(role=OrderContact.Role.CUSTOMER).select_related("contact").first()
    hidden = hides_customer_phone(request.user, order=order, appeal=order.appeal if order.appeal_id else None)
    name = link.contact.full_name if link is not None else ""
    phone = "" if hidden or link is None else link.contact.phone
    return {
        "id": order.id,
        "number": order.number,
        "customer_name": name,
        "customer_phone": phone,
        "client_email": order.client_email,
        "client_address": order.client_address,
        "phone_hidden": hidden,
    }


class PreviousCustomerView(APIView):
    def get(self, request):
        require(request.user, Cap.ORDERS_ALL, Cap.ORDERS_OWN)
        order = visible_orders(request.user).select_related("appeal").order_by("-created_at", "-id").first()
        if order is None:
            return Response(
                {
                    "id": None,
                    "number": "",
                    "customer_name": "",
                    "customer_phone": "",
                    "client_email": "",
                    "client_address": "",
                    "phone_hidden": False,
                }
            )
        return Response(customer_copy_payload(request, order))


class OrderCustomerCopyView(APIView):
    def get(self, request, pk):
        if not agent_only(request.user):
            raise PermissionDenied("Связать заказ может агент.")
        order = (
            Order.objects.filter(pk=pk, agent=request.user, deleted_at__isnull=True)
            .select_related("appeal")
            .first()
        )
        if order is None:
            raise NotFound("Заказ не найден.")
        return Response(customer_copy_payload(request, order))


def order_detail_payload(request, order):
    detail = Order.objects.prefetch_related(
        "order_contacts__contact",
        "lines",
        "assignments",
        "payments",
        "documents",
        "tasks",
    ).get(pk=order.pk)
    return OrderDetailSerializer(detail, context={"request": request}).data


class OrderAcceptView(APIView):
    def post(self, request, pk):
        order = order_or_404(request.user, pk)
        if not order_access(request.user, order)["accept_order"]:
            raise PermissionDenied("Заказ принимает диспетчер.")
        if order.accepted_at is None:
            order.accepted_by = request.user
            order.accepted_at = timezone.now()
            order.save(update_fields=["accepted_by", "accepted_at", "updated_at"])
            log_change(
                actor=request.user,
                entity_type="order",
                entity_id=order.id,
                field="accepted_at",
                field_label="Заказ принят",
                old_value="",
                new_value=display_user(request.user),
                appeal=order.appeal,
                order=order,
            )
        return Response(order_detail_payload(request, order))


class OrderChangeRequestView(APIView):
    def post(self, request, pk):
        order = order_or_404(request.user, pk)
        if not order_access(request.user, order)["request_change"]:
            raise PermissionDenied("Правку по заказу отправляют запросом директору.")
        text = str(request.data.get("text") or "").strip()
        if not text:
            return Response({"detail": "Напишите, что нужно поправить."}, status=400)
        row = OrderChangeRequest.objects.create(order=order, author=request.user, text=text)
        log_change(
            actor=request.user,
            entity_type="order",
            entity_id=order.id,
            field="change_request",
            field_label="Запрос на правку",
            old_value="",
            new_value=text,
            appeal=order.appeal,
            order=order,
        )
        notify_directors(order, f"{order.number}: запрос на правку. {text}")
        return Response(order_detail_payload(request, order), status=201)


class OrderChangeRequestReadView(APIView):
    def post(self, request, pk, request_pk):
        if not has_director_access(request.user):
            raise PermissionDenied("Запрос на правку читает директор.")
        order = order_or_404(request.user, pk)
        row = order.change_requests.filter(pk=request_pk).first()
        if row is None:
            raise NotFound("Запрос не найден.")
        if row.state != OrderChangeRequest.State.READ:
            row.state = OrderChangeRequest.State.READ
            row.read_by = request.user
            row.read_at = timezone.now()
            row.save(update_fields=["state", "read_by", "read_at", "updated_at"])
        return Response(order_detail_payload(request, order))


class OrderReadyMarkView(APIView):
    def post(self, request, pk):
        order = order_or_404(request.user, pk)
        if not order_access(request.user, order)["mark_ready"]:
            raise PermissionDenied("Сборку и транспорт отмечает диспетчер.")
        kind = str(request.data.get("kind") or "")
        moment = timezone.now()
        if kind == "assembled":
            if order.assembled_at is None:
                order.assembled_at = moment
                order.save(update_fields=["assembled_at", "updated_at"])
                notify(order.agent, order, f"{order.number}: заказ собран.")
                log_change(
                    actor=request.user,
                    entity_type="order",
                    entity_id=order.id,
                    field="assembled_at",
                    field_label="Заказ собран",
                    old_value="",
                    new_value="Заказ собран",
                    order=order,
                )
        elif kind == "transport":
            if order.transport_marked_at is None:
                order.transport_marked_at = moment
                order.save(update_fields=["transport_marked_at", "updated_at"])
                notify(order.agent, order, f"{order.number}: транспорт назначен.")
                log_change(
                    actor=request.user,
                    entity_type="order",
                    entity_id=order.id,
                    field="transport_marked_at",
                    field_label="Транспорт назначен",
                    old_value="",
                    new_value="Транспорт назначен",
                    order=order,
                )
        else:
            return Response({"detail": "Укажите: заказ собран или транспорт назначен."}, status=400)
        return Response(order_detail_payload(request, order))


class OrderTakeView(APIView):
    def post(self, request, pk):
        order = order_or_404(request.user, pk)
        user = request.user
        if not (has(user, Cap.APPEALS_POOL) and not has(user, Cap.APPEALS_ALL)):
            raise PermissionDenied("Заявку принимает агент.")
        if order.agent_id != user.id:
            raise PermissionDenied("Это заказ другого агента.")
        if order.stage in {Order.Stage.CANCELLED, Order.Stage.COMPLETED}:
            raise PermissionDenied("Этот заказ уже закрыт.")
        if order.appeal_id:
            accept_appeal(order.appeal, user)
            order.refresh_from_db()
        elif order.stage in {Order.Stage.CREATED, Order.Stage.HANDED_TO_AGENT}:
            move_stage(order, Order.Stage.IN_WORK, user)
        return Response(order_detail_payload(request, order))


class OrderAnnulView(APIView):
    def post(self, request, pk):
        order = order_or_404(request.user, pk)
        if not order_access(request.user, order)["annul_order"]:
            raise PermissionDenied("Аннулирует заказ директор.")
        reason = str(request.data.get("reason") or "").strip() or order.cancellation_reason.strip()
        if not reason:
            return Response({"detail": "Укажите причину аннуляции."}, status=400)
        if order.stage != Order.Stage.CANCELLED:
            old = order.get_stage_display()
            requester = order.cancellation_requested_by
            order.stage = Order.Stage.CANCELLED
            order.cancel_reason = reason
            order.cancellation_state = Order.CancelRequest.NONE
            order.save(
                update_fields=["stage", "cancel_reason", "cancellation_state", "updated_at"]
            )
            log_change(
                actor=request.user,
                entity_type="order",
                entity_id=order.id,
                field="stage",
                field_label="Аннуляция",
                old_value=old,
                new_value=reason,
                appeal=order.appeal,
                order=order,
            )
            notify(requester, order, f"{order.number}: заказ аннулирован. {reason}")
        return Response(order_detail_payload(request, order))


class OrderCancellationRequestView(APIView):
    def post(self, request, pk):
        order = order_or_404(request.user, pk)
        if order_access(request.user, order)["annul_order"]:
            return Response({"detail": "Директор аннулирует заказ сам."}, status=400)
        if not order_access(request.user, order)["request_cancellation"]:
            raise PermissionDenied("Запросить аннуляцию нельзя.")
        if order.stage == Order.Stage.CANCELLED:
            return Response({"detail": "Заказ уже аннулирован."}, status=400)
        reason = str(request.data.get("reason") or "").strip()
        if not reason:
            return Response({"detail": "Опишите причину аннуляции."}, status=400)
        order.cancellation_state = Order.CancelRequest.PENDING
        order.cancellation_reason = reason
        order.cancellation_requested_by = request.user
        order.cancellation_requested_at = timezone.now()
        order.save(
            update_fields=[
                "cancellation_state",
                "cancellation_reason",
                "cancellation_requested_by",
                "cancellation_requested_at",
                "updated_at",
            ]
        )
        log_change(
            actor=request.user,
            entity_type="order",
            entity_id=order.id,
            field="cancellation_state",
            field_label="Запрос на аннуляцию",
            old_value="",
            new_value=reason,
            appeal=order.appeal,
            order=order,
        )
        notify_directors(order, f"{order.number}: запрос на аннуляцию. {reason}")
        return Response(order_detail_payload(request, order))


class OrderCancellationRejectView(APIView):
    def post(self, request, pk):
        order = order_or_404(request.user, pk)
        if not order_access(request.user, order)["annul_order"]:
            raise PermissionDenied("Запрос на аннуляцию рассматривает директор.")
        if order.cancellation_state != Order.CancelRequest.PENDING:
            return Response({"detail": "Нет запроса на аннуляцию."}, status=400)
        note = str(request.data.get("note") or "").strip()
        requester = order.cancellation_requested_by
        order.cancellation_state = Order.CancelRequest.REJECTED
        if note:
            order.cancellation_reason = f"{order.cancellation_reason}\nОтказ: {note}".strip()
        order.save(update_fields=["cancellation_state", "cancellation_reason", "updated_at"])
        log_change(
            actor=request.user,
            entity_type="order",
            entity_id=order.id,
            field="cancellation_state",
            field_label="Отказ в аннуляции",
            old_value="Запрос на аннуляцию",
            new_value=note or "Без комментария",
            appeal=order.appeal,
            order=order,
        )
        notify(requester, order, f"{order.number}: директор не аннулировал заказ.")
        return Response(order_detail_payload(request, order))


class PaymentReconcileView(APIView):
    def post(self, request, order_pk, pk):
        order = order_or_404(request.user, order_pk)
        if not sees_order_money(request.user, order):
            raise NotFound("Заказ не найден.")
        if not order_access(request.user, order)["reconcile_payment"]:
            raise PermissionDenied("Сверку оплаты делает директор.")
        payment = get_object_or_404(order.payments, pk=pk)
        stage = order.stage
        settlement = order.settlement_status
        if not payment.reconciled:
            payment.reconciled = True
            payment.reconciled_at = timezone.now()
            payment.reconciled_by = request.user
            payment.save(update_fields=["reconciled", "reconciled_at", "reconciled_by", "updated_at"])
            log_change(
                actor=request.user,
                entity_type="payment",
                entity_id=payment.id,
                field="reconciled",
                field_label="Сверка оплаты",
                old_value="не сверено",
                new_value="сверено",
                order=order,
            )
        order.refresh_from_db()
        if order.stage != stage or order.settlement_status != settlement:
            return Response({"detail": "Сверка не должна менять этап или оплату заказа."}, status=500)
        return Response(PaymentSerializer(payment, context={"request": request}).data)


class PaymentProviderCallbackView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        token = settings.PAYMENT_PROVIDER_TOKEN
        header = request.headers.get("X-Provider-Token", "")
        if not token or header != token:
            return Response({"detail": "Модуль эквайринга не подключён."}, status=404)
        payment = Payment.objects.filter(pk=request.data.get("payment_id"), awaiting_provider=True).first()
        if payment is None:
            return Response({"detail": "Платёж не найден."}, status=404)
        payment.awaiting_provider = False
        payment.confirm_status = Payment.Confirm.CONFIRMED
        payment.save(update_fields=["awaiting_provider", "confirm_status", "updated_at"])
        refresh_settlement(payment.order, actor=None)
        return Response({"ok": True, "payment_id": payment.id})


def visible_notifications(user):
    return Notification.objects.filter(user=user).exclude(order__deleted_at__isnull=False)


class OrderPaidView(APIView):
    def post(self, request, pk):
        order = order_or_404(request.user, pk)
        if not order_access(request.user, order)["close_order"]:
            raise PermissionDenied("Оплату отмечает директор.")
        if order.stage == Order.Stage.CANCELLED:
            return Response({"detail": "Аннулированный заказ не отмечается оплаченным."}, status=400)
        mark_order_paid(order, request.user)
        return Response(order_detail_payload(request, order))


class NotificationListView(APIView):
    def get(self, request):
        unread_rows = visible_notifications(request.user).filter(read_at__isnull=True)
        rows = unread_rows.select_related("order")[:40]
        unread = unread_rows.count()
        return Response(
            {
                "unread": unread,
                "items": [
                    {
                        "id": row.id,
                        "text": row.text,
                        "order_id": row.order_id,
                        "order_number": row.order.number if row.order_id else "",
                        "created_at": row.created_at,
                        "read": row.read_at is not None,
                    }
                    for row in rows
                ],
            }
        )

    def post(self, request):
        rows = visible_notifications(request.user).filter(read_at__isnull=True)
        note_id = request.data.get("id")
        if note_id not in (None, ""):
            try:
                note_id = int(note_id)
            except (TypeError, ValueError):
                return Response({"detail": "Укажите уведомление."}, status=400)
            rows = rows.filter(pk=note_id)
            if not rows.exists():
                raise NotFound("Уведомление не найдено.")
        rows.update(read_at=timezone.now())
        return Response({"ok": True})


def make_catalog(catalog_model, field_names, search_fields, read_caps):
    class Serializer(serializers_mod().ModelSerializer):
        class Meta:
            model = catalog_model
            fields = list(field_names)

    class ViewSet(IdempotentCreateMixin, viewsets.ModelViewSet):
        queryset = catalog_model.objects.all()
        serializer_class = Serializer
        http_method_names = ["get", "post", "patch", "head", "options"]

        def initial(self, request, *args, **kwargs):
            super().initial(request, *args, **kwargs)
            if request.method in ("POST", "PUT", "PATCH"):
                require(request.user, Cap.DIRECTORIES_WRITE)
            else:
                require(request.user, *read_caps)

        def get_queryset(self):
            queryset = catalog_model.objects.all().order_by("name")
            query = self.request.query_params.get("q", "").strip()
            if query and search_fields:
                condition = Q()
                for field in search_fields:
                    condition |= Q(**{f"{field}__icontains": query})
                queryset = queryset.filter(condition)
            return queryset

    ViewSet.__name__ = f"{catalog_model.__name__}ViewSet"
    return ViewSet


def serializers_mod():
    from rest_framework import serializers

    return serializers


CATALOG_FIELDS = ["id", "name", "is_test"]

SourceViewSet = make_catalog(
    AppealSource, CATALOG_FIELDS, ["name"], (Cap.SOURCES_READ, Cap.DIRECTORIES_WRITE)
)
DirectionViewSet = make_catalog(
    ServiceDirection,
    CATALOG_FIELDS,
    ["name"],
    (Cap.CATALOG_READ, Cap.ORDERS_WRITE, Cap.ORDERS_ALL, Cap.ORDER_INTAKE, Cap.DIRECTORIES_WRITE),
)
PlaceViewSet = make_catalog(
    Place,
    ["id", "name", "address", "is_morgue", "is_test"],
    ["name", "address"],
    (Cap.PLACES_READ, Cap.LOGISTICS, Cap.ORDERS_WRITE, Cap.ORDER_INTAKE, Cap.DIRECTORIES_WRITE),
)


def _place_queryset(self):
    queryset = Place.objects.all().order_by("name")
    query = self.request.query_params.get("q", "").strip()
    if query:
        queryset = queryset.filter(Q(name__icontains=query) | Q(address__icontains=query))
    user = self.request.user
    broad = (
        has(user, Cap.PLACES_READ)
        or has(user, Cap.LOGISTICS)
        or has(user, Cap.ORDER_INTAKE)
        or has(user, Cap.DIRECTORIES_WRITE)
    )
    if self.request.query_params.get("morgue") == "1" or not broad:
        queryset = queryset.filter(is_morgue=True)
    return queryset


PlaceViewSet.get_queryset = _place_queryset
VehicleViewSet = make_catalog(
    Vehicle,
    ["id", "name", "plate", "is_test"],
    ["name", "plate"],
    (Cap.PLACES_READ, Cap.LOGISTICS, Cap.ORDER_INTAKE, Cap.DIRECTORIES_WRITE),
)
CrewViewSet = make_catalog(
    Crew, CATALOG_FIELDS, ["name"], (Cap.PLACES_READ, Cap.LOGISTICS, Cap.ORDER_INTAKE, Cap.DIRECTORIES_WRITE)
)
ContractorViewSet = make_catalog(
    Contractor,
    ["id", "name", "phone", "note", "is_test"],
    ["name", "phone"],
    (Cap.PLACES_READ, Cap.LOGISTICS, Cap.ORDER_INTAKE, Cap.DIRECTORIES_WRITE),
)
class ProductCatalogPagination(PageNumberPagination):
    page_size = 1000


class ProductViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = SalesProductSerializer
    pagination_class = ProductCatalogPagination

    def get_queryset(self):
        require(self.request.user, Cap.CATALOG_READ, Cap.DIRECTORIES_WRITE)
        rows = Product.objects.filter(is_hidden=False)
        query = self.request.query_params.get("q", "").strip()
        if query:
            rows = rows.filter(Q(name__icontains=query) | Q(sku__icontains=query))
        return rows.order_by(F("default_price").desc(nulls_last=True), "name", "pk")


class ManagedProductPagination(PageNumberPagination):
    page_size = 50


class ManagedCatalogAccess:
    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if not has_director_access(request.user):
            raise PermissionDenied("Каталогом управляют директор и суперадминистратор.")


class ManagedProductViewSet(ManagedCatalogAccess, IdempotentCreateMixin, viewsets.ModelViewSet):
    serializer_class = ProductSerializer
    pagination_class = ManagedProductPagination
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        rows = Product.objects.select_related("section", "group")
        if self.action == "partial_update":
            rows = rows.select_for_update(of=("self",))
        if self.action == "list":
            params = self.request.query_params
            query = params.get("q", "").strip()
            if query:
                rows = rows.filter(Q(name__icontains=query) | Q(sku__icontains=query))
            section = params.get("section")
            if section == "none":
                rows = rows.filter(section__isnull=True)
            elif section:
                if not section.isascii() or not section.isdecimal():
                    raise ValidationError({"section": "Укажите номер раздела."})
                rows = rows.filter(section_id=int(section))
            visibility = params.get("visibility")
            if visibility in ("visible", "hidden"):
                rows = rows.filter(is_hidden=visibility == "hidden")
        return rows.order_by(
            F("section__sort_order").asc(nulls_last=True), "section_id",
            F("group__sort_order").asc(nulls_last=True), "group_id", "name", "pk",
        )

    @transaction.atomic
    def partial_update(self, request, *args, **kwargs):
        return super().partial_update(request, *args, **kwargs)

    @transaction.atomic
    def destroy(self, request, *args, **kwargs):
        product = get_object_or_404(Product.objects.select_for_update(), pk=kwargs["pk"])
        if product.lines.exists():
            return Response(
                {"detail": "Товар есть в заказах. Чтобы убрать его из выбора, скройте его в каталоге."},
                status=409,
            )
        product.delete()
        return Response(status=204)


class CatalogSectionViewSet(viewsets.ReadOnlyModelViewSet):
    def get_queryset(self):
        require(self.request.user, Cap.CATALOG_READ, Cap.DIRECTORIES_WRITE)
        return CatalogSection.objects.prefetch_related("groups").order_by("sort_order", "id")

    def get_serializer_class(self):
        from rest_framework import serializers

        class Serializer(serializers.ModelSerializer):
            groups = serializers.SerializerMethodField()

            class Meta:
                model = CatalogSection
                fields = ["id", "name", "sort_order", "groups"]

            def get_groups(self, obj):
                rows = obj.groups.all()
                if self.context["request"].query_params.get("filled") == "1":
                    rows = obj.groups.filter(products__is_hidden=False).distinct()
                return [{"id": row.id, "name": row.name} for row in rows]

        return Serializer


class ManagedCatalogSectionViewSet(ManagedCatalogAccess, CatalogSectionViewSet):
    pagination_class = None


class AppealAcceptView(APIView):
    def post(self, request, pk):
        expire_unaccepted()
        remind_unconfirmed_contractors()
        if not (has(request.user, Cap.APPEALS_POOL) and not has(request.user, Cap.APPEALS_ALL)):
            raise PermissionDenied("Заявку из пула принимает агент.")
        appeal = visible_appeals(request.user).filter(pk=pk).select_related("source", "agent", "dispatcher").first()
        if appeal is None:
            raise NotFound("Обращение не найдено.")
        accept_appeal(appeal, request.user)
        appeal.refresh_from_db()
        return Response(AppealSerializer(appeal, context={"request": request}).data)


class CashDeskView(APIView):
    def get(self, request):
        if not (has(request.user, Cap.FINANCES) or has(request.user, Cap.OWN_PAYMENTS)):
            raise PermissionDenied("Касса доступна агенту по своим заказам и тем, у кого есть финансы.")
        return Response(cash_book(request.user))


class KpiView(APIView):
    def get(self, request):
        from django.contrib.auth import get_user_model

        from .models import StaffRole

        user = request.user
        show_money = has(user, Cap.FINANCES) or has(user, Cap.LOGISTICS) or has(user, Cap.OWN_PAYMENTS)

        def present(row):
            if show_money:
                return row
            hidden = dict(row)
            hidden.pop("orders_total", None)
            hidden.pop("agent_percent", None)
            return hidden

        if has(user, Cap.REPORTS) or has(user, Cap.ORDERS_ALL):
            agents = get_user_model().objects.filter(is_active=True, staff_roles__role=StaffRole.Code.AGENT).distinct()
            return Response(
                {
                    "scope": "all",
                    "accept_limit_minutes": agent_kpi(user)["accept_limit_minutes"],
                    "agents": [present(agent_kpi(agent)) for agent in agents],
                }
            )
        if has(user, Cap.ORDERS_OWN):
            row = present(agent_kpi(user))
            return Response({"scope": "own", "accept_limit_minutes": row["accept_limit_minutes"], "agents": [row]})
        raise PermissionDenied("Показатели агента доступны агенту, директору и администратору-логисту.")


class OrderComplaintView(APIView):
    def post(self, request, pk):
        order = order_or_404(request.user, pk)
        if not (has(request.user, Cap.APPEALS_ALL) or has(request.user, Cap.REPORTS)):
            raise PermissionDenied("Рекламацию записывает диспетчер или директор.")
        text = str(request.data.get("text") or "").strip()
        if not text:
            return Response({"detail": "Напишите, в чём рекламация."}, status=400)
        from .models import Complaint

        row = Complaint.objects.create(order=order, text=text, created_by=request.user, is_test=order.is_test)
        return Response({"id": row.id, "text": row.text, "order_id": order.id}, status=201)


class OrderRatingView(APIView):
    def post(self, request, pk):
        order = order_or_404(request.user, pk)
        if not (has(request.user, Cap.APPEALS_ALL) or has(request.user, Cap.REPORTS)):
            raise PermissionDenied("Оценку клиента записывает диспетчер или директор.")
        try:
            score = int(request.data.get("score"))
        except (TypeError, ValueError):
            return Response({"detail": "Оценка — число от 1 до 5."}, status=400)
        if score < 1 or score > 5:
            return Response({"detail": "Оценка — число от 1 до 5."}, status=400)
        from .models import ClientRating

        row, _created = ClientRating.objects.update_or_create(
            order=order,
            defaults={"score": score, "note": str(request.data.get("note") or "")[:1000], "created_by": request.user},
        )
        return Response({"id": row.id, "score": row.score, "order_id": order.id})
