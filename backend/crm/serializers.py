from django.db.models import Q
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied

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
    Order,
    OrderContact,
    OrderLine,
    Payment,
    Place,
    Product,
    ServiceDirection,
    StaffTask,
    Vehicle,
)
from .services import (
    LINE_LABELS,
    accept_appeal,
    appeal_snapshot,
    create_order,
    find_phone_matches,
    line_snapshot,
    log_change,
    log_diff,
    open_agent_order_appeal,
    order_stage_label,
    order_snapshot,
    ORDER_LABELS,
)
from .access import Cap, has, has_director_access, hides_contact_phone, hides_customer_phone, sees_order_money
from .utils import display_user, format_money, scrub_phones


class ProductSerializer(serializers.ModelSerializer):
    section_name = serializers.CharField(source="section.name", read_only=True, default=None)
    group_name = serializers.CharField(source="group.name", read_only=True, default=None)

    class Meta:
        model = Product
        fields = [
            "id", "sku", "name", "unit", "image", "default_price", "options", "is_hidden",
            "is_test", "section", "section_name", "group", "group_name", "created_at", "updated_at",
        ]
        read_only_fields = ["created_at", "updated_at"]
        extra_kwargs = {"default_price": {"min_value": 0}}

    def validate_options(self, value):
        if not isinstance(value, dict):
            raise serializers.ValidationError("Укажите варианты в виде объекта JSON.")
        for field in ("colors", "lengths", "inscriptions"):
            if field in value and (
                not isinstance(value[field], list) or not all(isinstance(item, str) for item in value[field])
            ):
                raise serializers.ValidationError(f"{field}: укажите список строк.")
        for field in ("sizes", "heights"):
            if field in value and (
                not isinstance(value[field], list) or not all(
                    isinstance(item, dict)
                    and isinstance(item.get("name"), str)
                    and isinstance(item.get("price"), (str, int, float))
                    for item in value[field]
                )
            ):
                raise serializers.ValidationError(f"{field}: укажите список вариантов с названием и ценой.")
            price_field = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0)
            for item in value.get(field, []):
                try:
                    price_field.run_validation(item["price"])
                except serializers.ValidationError:
                    raise serializers.ValidationError(f"{field}: укажите корректную цену каждого варианта.") from None
        if "description" in value and not isinstance(value["description"], str):
            raise serializers.ValidationError("description: укажите текст.")
        if "crematorium" in value and not isinstance(value["crematorium"], bool):
            raise serializers.ValidationError("crematorium: укажите да или нет.")
        return value

    def validate(self, attrs):
        group = attrs.get("group", self.instance.group if self.instance else None)
        section = attrs.get("section", self.instance.section if self.instance else None)
        if {"group", "section"} & attrs.keys() and group and group.section_id != getattr(section, "pk", None):
            raise serializers.ValidationError({"group": "Категория должна относиться к выбранному разделу."})
        return attrs


class SalesProductSerializer(ProductSerializer):
    class Meta(ProductSerializer.Meta):
        fields = ["id", "sku", "name", "unit", "image", "default_price", "options", "is_test", "section", "group"]
        read_only_fields = fields


class StaffBriefSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    name = serializers.SerializerMethodField()

    def get_name(self, obj):
        return display_user(obj)


class NameIdSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    name = serializers.CharField()


class PlaceBriefSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    name = serializers.CharField()
    address = serializers.CharField()


class ContactBriefSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    name = serializers.SerializerMethodField()

    def get_name(self, obj):
        return obj.full_name or obj.phone or f"Контакт {obj.pk}"


class AppealBriefSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    number = serializers.CharField()


class HistorySerializer(serializers.ModelSerializer):
    actor_name = serializers.SerializerMethodField()

    class Meta:
        model = HistoryEntry
        fields = [
            "id",
            "created_at",
            "actor_name",
            "entity_type",
            "entity_id",
            "field",
            "field_label",
            "old_value",
            "new_value",
            "appeal",
            "order",
        ]

    def get_actor_name(self, obj):
        return display_user(obj.actor)

    def to_representation(self, instance):
        data = super().to_representation(instance)
        request = self.context.get("request")
        user = getattr(request, "user", None)
        hidden = bool(
            user
            and hides_customer_phone(
                user,
                appeal=instance.appeal,
                order=instance.order,
            )
        )
        if hidden and (instance.field == "phone" or "телефон" in instance.field_label.lower()):
            data["old_value"] = ""
            data["new_value"] = "номер скрыт"
        elif hidden:
            data["old_value"] = scrub_phones(data.get("old_value") or "")
            data["new_value"] = scrub_phones(data.get("new_value") or "")
        return data


class AutomationSettingSerializer(serializers.ModelSerializer):
    class Meta:
        model = AutomationSetting
        fields = ["code", "title", "hours", "minutes"]
        read_only_fields = ["code", "title"]


def apply_phone_privacy(data, hidden):
    data["phone_hidden"] = bool(hidden)
    if not hidden:
        return data
    for key in ("phone", "customer_phone", "extra_contacts"):
        if key in data:
            data[key] = ""
    for key in ("summary", "next_step", "comment", "first_contact", "note", "title", "reason"):
        if data.get(key):
            data[key] = scrub_phones(data[key])
    if "possible_matches" in data:
        data["possible_matches"] = {"appeals": [], "contacts": [], "orders": []}
    for row in data.get("appeals") or []:
        if isinstance(row, dict):
            row["phone"] = ""
    return data


def appeal_row(item):
    return {
        "id": item.id,
        "number": item.number,
        "person_name": item.person_name,
        "phone": item.phone,
        "status": item.status,
        "status_label": item.get_status_display(),
        "source": {"id": item.source_id, "name": item.source.name} if item.source_id else None,
        "created_at": item.created_at,
    }


class CompanySerializer(serializers.ModelSerializer):
    source = NameIdSerializer(read_only=True)
    source_id = serializers.PrimaryKeyRelatedField(
        source="source",
        queryset=AppealSource.objects.all(),
        write_only=True,
        allow_null=True,
        required=False,
    )
    contacts = serializers.SerializerMethodField()
    appeals = serializers.SerializerMethodField()

    class Meta:
        model = Company
        fields = [
            "id",
            "name",
            "phone",
            "note",
            "source",
            "source_id",
            "is_test",
            "created_at",
            "updated_at",
            "contacts",
            "appeals",
        ]
        read_only_fields = ["created_at", "updated_at"]

    def validate_name(self, value):
        if not str(value).strip():
            raise serializers.ValidationError("Укажите название компании.")
        return str(value).strip()

    def get_contacts(self, obj):
        if not self.context.get("detail"):
            return []
        return [
            {"id": item.id, "full_name": item.full_name, "phone": item.phone}
            for item in obj.contacts.all().order_by("full_name", "id")[:50]
        ]

    def get_appeals(self, obj):
        if not self.context.get("detail"):
            return []
        phones = [item.phone_normalized for item in obj.contacts.all() if item.phone_normalized]
        condition = Q(deal__company=obj) | Q(deal__contact__company=obj)
        if phones:
            condition |= Q(phone_normalized__in=phones)
        rows = (
            Appeal.objects.filter(condition)
            .select_related("source")
            .distinct()
            .order_by("-created_at")[:30]
        )
        return [appeal_row(item) for item in rows]


class ContactSerializer(serializers.ModelSerializer):
    preferred_label = serializers.CharField(source="get_preferred_channel_display", read_only=True)
    company = NameIdSerializer(read_only=True)
    company_id = serializers.PrimaryKeyRelatedField(
        source="company",
        queryset=Company.objects.all(),
        write_only=True,
        allow_null=True,
        required=False,
    )
    source = NameIdSerializer(read_only=True)
    source_id = serializers.PrimaryKeyRelatedField(
        source="source",
        queryset=AppealSource.objects.all(),
        write_only=True,
        allow_null=True,
        required=False,
    )
    possible_matches = serializers.SerializerMethodField()
    linked_orders = serializers.SerializerMethodField()
    appeals = serializers.SerializerMethodField()

    class Meta:
        model = Contact
        fields = [
            "id",
            "full_name",
            "phone",
            "extra_contacts",
            "company",
            "company_id",
            "source",
            "source_id",
            "preferred_channel",
            "preferred_label",
            "is_test",
            "created_at",
            "updated_at",
            "possible_matches",
            "linked_orders",
            "appeals",
        ]
        read_only_fields = ["created_at", "updated_at"]

    def get_possible_matches(self, obj):
        if not self.context.get("include_matches"):
            return {"appeals": [], "contacts": []}
        return find_phone_matches(obj.phone_normalized, exclude_contact_id=obj.pk)

    def get_linked_orders(self, obj):
        if not self.context.get("detail"):
            return []
        request = self.context.get("request")
        user = getattr(request, "user", None)
        rows = []
        links = obj.order_links.select_related(
            "order",
            "order__deceased",
            "order__morgue",
            "order__burial_place",
            "order__appeal",
        ).prefetch_related("order__order_contacts__contact")
        for link in links:
            order = link.order
            if order.deleted_at is not None:
                continue
            hidden = bool(
                user and hides_customer_phone(user, order=order, appeal=order.appeal if order.appeal_id else None)
            )
            customer_name = ""
            customer_phone = ""
            for item in order.order_contacts.all():
                if item.role != OrderContact.Role.CUSTOMER:
                    continue
                customer_name = item.contact.full_name
                customer_phone = "" if hidden else item.contact.phone
                break
            rows.append(
                {
                    "id": link.order_id,
                    "number": order.number,
                    "role": link.role,
                    "role_label": link.get_role_display(),
                    "stage": order.stage,
                    "stage_label": order_stage_label(order),
                    "deceased_name": order.deceased.full_name if order.deceased_id and order.deceased else "",
                    "customer_name": customer_name,
                    "customer_phone": customer_phone,
                    "phone_hidden": hidden,
                    "client_address": order.client_address,
                    "morgue_name": order.morgue.name if order.morgue_id and order.morgue else "",
                    "delivery_at": order.belongings_delivery_at,
                    "burial_place_name": order.burial_place.name if order.burial_place_id and order.burial_place else "",
                    "burial_at": order.farewell_departure_at,
                }
            )
        return rows

    def get_appeals(self, obj):
        if not self.context.get("detail"):
            return []
        condition = Q(deal__contact=obj)
        if obj.phone_normalized:
            condition |= Q(phone_normalized=obj.phone_normalized)
        appeals = (
            Appeal.objects.filter(condition).select_related("source").distinct().order_by("-created_at")[:30]
        )
        return [appeal_row(item) for item in appeals]

    def to_representation(self, instance):
        data = super().to_representation(instance)
        request = self.context.get("request")
        user = getattr(request, "user", None)
        return apply_phone_privacy(data, bool(user and hides_contact_phone(user, instance)))

    def validate(self, attrs):
        name = attrs.get("full_name", getattr(self.instance, "full_name", ""))
        phone = attrs.get("phone", getattr(self.instance, "phone", ""))
        extra = attrs.get("extra_contacts", getattr(self.instance, "extra_contacts", ""))
        if not str(name).strip() and not str(phone).strip() and not str(extra).strip():
            raise serializers.ValidationError("Укажите имя, телефон или дополнительный контакт.")
        return attrs


class DeceasedSerializer(serializers.ModelSerializer):
    class Meta:
        model = Deceased
        fields = ["id", "full_name", "birth_date", "death_date", "death_place", "is_test", "created_at"]
        read_only_fields = ["created_at"]

    def validate_full_name(self, value):
        if not value.strip():
            raise serializers.ValidationError("Укажите ФИО.")
        return value.strip()

    def validate(self, attrs):
        birth = attrs.get("birth_date", getattr(self.instance, "birth_date", None))
        death = attrs.get("death_date", getattr(self.instance, "death_date", None))
        if birth and death and death < birth:
            raise serializers.ValidationError({"death_date": "Дата смерти раньше даты рождения."})
        return attrs


class AppealSerializer(serializers.ModelSerializer):
    channel_label = serializers.CharField(source="get_channel_display", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    source = NameIdSerializer(read_only=True)
    source_id = serializers.PrimaryKeyRelatedField(
        source="source",
        queryset=AppealSource.objects.all(),
        write_only=True,
        allow_null=True,
        required=False,
    )
    dispatcher = StaffBriefSerializer(read_only=True)
    dispatcher_id = serializers.PrimaryKeyRelatedField(
        source="dispatcher",
        queryset=Appeal._meta.get_field("dispatcher").related_model.objects.all(),
        write_only=True,
        allow_null=True,
        required=False,
    )
    agent = StaffBriefSerializer(read_only=True)
    agent_id = serializers.PrimaryKeyRelatedField(
        source="agent",
        queryset=Appeal._meta.get_field("agent").related_model.objects.all(),
        write_only=True,
        allow_null=True,
        required=False,
    )
    deal = serializers.SerializerMethodField()
    duplicate_of = AppealBriefSerializer(read_only=True)
    duplicate_of_id = serializers.PrimaryKeyRelatedField(
        source="duplicate_of",
        queryset=Appeal.objects.all(),
        write_only=True,
        allow_null=True,
        required=False,
    )
    possible_matches = serializers.SerializerMethodField()
    phone_withheld = serializers.BooleanField(read_only=True)
    will_call_at = serializers.DateTimeField(read_only=True)
    phone_hidden = serializers.SerializerMethodField()
    is_repeat = serializers.BooleanField(read_only=True)
    recommender = ContactBriefSerializer(read_only=True)
    recommender_id = serializers.PrimaryKeyRelatedField(
        source="recommender",
        queryset=Contact.objects.all(),
        write_only=True,
        allow_null=True,
        required=False,
    )
    morgue = PlaceBriefSerializer(read_only=True)
    morgue_id = serializers.PrimaryKeyRelatedField(
        source="morgue",
        queryset=Place.objects.filter(is_morgue=True),
        write_only=True,
        allow_null=True,
        required=False,
    )
    burial_place = PlaceBriefSerializer(read_only=True)
    burial_place_id = serializers.PrimaryKeyRelatedField(
        source="burial_place",
        queryset=Place.objects.filter(is_cemetery=True),
        write_only=True,
        allow_null=True,
        required=False,
    )
    attracted_by = StaffBriefSerializer(read_only=True)
    assigned_at = serializers.DateTimeField(read_only=True)
    accepted_at = serializers.DateTimeField(read_only=True)
    can_delete = serializers.SerializerMethodField()

    def get_can_delete(self, obj):
        request = self.context.get("request")
        user = getattr(request, "user", None)
        return bool(user and has_director_access(user))

    class Meta:
        model = Appeal
        fields = [
            "id",
            "number",
            "channel",
            "channel_label",
            "source",
            "source_id",
            "phone",
            "person_name",
            "summary",
            "dispatcher",
            "dispatcher_id",
            "agent",
            "agent_id",
            "status",
            "status_label",
            "next_step",
            "task_due",
            "reason",
            "deal",
            "duplicate_of",
            "duplicate_of_id",
            "is_test",
            "possible_matches",
            "phone_withheld",
            "will_call_at",
            "phone_hidden",
            "is_repeat",
            "recommender",
            "recommender_id",
            "morgue",
            "morgue_id",
            "burial_place",
            "burial_place_id",
            "attracted_by",
            "assigned_at",
            "accepted_at",
            "can_delete",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["number", "created_at", "updated_at", "can_delete"]

    def get_possible_matches(self, obj):
        if not self.context.get("include_matches"):
            return {"appeals": [], "contacts": []}
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if user and hides_customer_phone(user, appeal=obj):
            return {"appeals": [], "contacts": [], "orders": []}
        matches = find_phone_matches(obj.phone_normalized, exclude_appeal_id=obj.pk)
        return _visible_match_orders(user, matches)

    def get_phone_hidden(self, obj):
        request = self.context.get("request")
        user = getattr(request, "user", None)
        return bool(user and hides_customer_phone(user, appeal=obj))

    def to_representation(self, instance):
        data = super().to_representation(instance)
        return apply_phone_privacy(data, data.get("phone_hidden"))

    def get_deal(self, obj):
        try:
            deal = obj.deal
        except Deal.DoesNotExist:
            return None
        return {
            "id": deal.id,
            "number": deal.number,
            "stage": deal.stage,
            "stage_label": deal.get_stage_display(),
        }

    def validate(self, attrs):
        status = attrs.get("status", getattr(self.instance, "status", Appeal.Status.NEW))
        reason = attrs.get("reason", getattr(self.instance, "reason", ""))
        if status in {Appeal.Status.REFUSED, Appeal.Status.CANCELLED, Appeal.Status.DUPLICATE}:
            if not str(reason).strip():
                raise serializers.ValidationError({"reason": "Укажите причину."})
        duplicate_of = attrs.get("duplicate_of", getattr(self.instance, "duplicate_of", None))
        if status == Appeal.Status.DUPLICATE and duplicate_of is None:
            raise serializers.ValidationError({"duplicate_of_id": "Укажите исходное обращение."})
        if (
            self.instance is not None
            and duplicate_of is not None
            and duplicate_of.pk == self.instance.pk
        ):
            raise serializers.ValidationError(
                {"duplicate_of_id": "Обращение не может быть дублем самого себя."}
            )
        if self.instance is None:
            phone = attrs.get("phone", "")
            summary = attrs.get("summary", "")
            if not str(phone).strip() and not str(summary).strip():
                raise serializers.ValidationError("Укажите телефон или суть запроса.")
        return attrs


class OrderContactSerializer(serializers.ModelSerializer):
    contact = ContactSerializer(read_only=True)
    contact_id = serializers.PrimaryKeyRelatedField(
        source="contact",
        queryset=Contact.objects.all(),
        write_only=True,
        required=False,
    )
    full_name = serializers.CharField(write_only=True, required=False, allow_blank=True)
    phone = serializers.CharField(write_only=True, required=False, allow_blank=True)
    role_label = serializers.CharField(source="get_role_display", read_only=True)

    class Meta:
        model = OrderContact
        fields = ["id", "contact", "contact_id", "full_name", "phone", "role", "role_label"]

    def validate(self, attrs):
        order = self.context["order"]
        creating_new = bool(str(attrs.get("full_name", "")).strip() or str(attrs.get("phone", "")).strip())
        contact = attrs.get("contact")
        if self.instance is None and creating_new and contact is not None:
            raise serializers.ValidationError(
                "Выберите существующий контакт или создайте новый."
            )
        if self.instance is None and not creating_new and contact is None:
            raise serializers.ValidationError("Укажите контакт.")
        role = attrs.get("role", getattr(self.instance, "role", None))
        if role == OrderContact.Role.CUSTOMER:
            existing = order.order_contacts.filter(role=OrderContact.Role.CUSTOMER)
            if self.instance is not None:
                existing = existing.exclude(pk=self.instance.pk)
            if existing.exists():
                raise serializers.ValidationError(
                    {
                        "role": "В заказе уже есть заказчик. Сначала смените его роль на дополнительный контакт."
                    }
                )
        return attrs

    def create(self, validated_data):
        full_name = validated_data.pop("full_name", "")
        phone = validated_data.pop("phone", "")
        if validated_data.get("contact") is None:
            validated_data["contact"] = Contact.objects.create(
                full_name=full_name.strip(),
                phone=phone.strip(),
                is_test=self.context["order"].is_test,
            )
        return super().create(validated_data)


class OrderLineSerializer(serializers.ModelSerializer):
    product = NameIdSerializer(read_only=True)
    product_id = serializers.PrimaryKeyRelatedField(
        source="product",
        queryset=Product.objects.all(),
        write_only=True,
        allow_null=True,
        required=False,
    )
    contractor = NameIdSerializer(read_only=True)
    contractor_id = serializers.PrimaryKeyRelatedField(
        source="contractor",
        queryset=Contractor.objects.all(),
        write_only=True,
        allow_null=True,
        required=False,
    )
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    delivery_label = serializers.SerializerMethodField()
    amount = serializers.SerializerMethodField()

    class Meta:
        model = OrderLine
        fields = [
            "id",
            "product",
            "product_id",
            "name",
            "quantity",
            "unit",
            "price",
            "amount",
            "contractor",
            "contractor_id",
            "status",
            "status_label",
            "delivery",
            "delivery_label",
        ]

    def get_amount(self, obj):
        return format_money(obj.amount)

    def validate(self, attrs):
        product = attrs.get("product", getattr(self.instance, "product", None))
        if (
            product is not None
            and product.is_hidden
            and (self.instance is None or self.instance.product_id != product.pk)
        ):
            raise serializers.ValidationError({"product_id": "Товар скрыт в каталоге."})
        if self.instance is None and product is not None:
            if not str(attrs.get("name", "")).strip():
                attrs["name"] = product.name
            if not str(attrs.get("unit", "")).strip():
                attrs["unit"] = product.unit
            if "price" not in self.initial_data and product.default_price is not None:
                attrs["price"] = product.default_price
        name = attrs.get("name", getattr(self.instance, "name", ""))
        if not str(name).strip():
            raise serializers.ValidationError({"name": "Укажите наименование."})
        quantity = attrs.get("quantity", getattr(self.instance, "quantity", None))
        if quantity is None or quantity <= 0:
            raise serializers.ValidationError({"quantity": "Количество должно быть больше нуля."})
        price = attrs.get("price", getattr(self.instance, "price", 0))
        if price < 0:
            raise serializers.ValidationError({"price": "Цена не может быть отрицательной."})
        delivery = attrs.get("delivery", getattr(self.instance, "delivery", ""))
        if delivery and delivery not in {item.value for item in OrderLine.Delivery}:
            raise serializers.ValidationError({"delivery": "Способ доставки не из списка."})
        return attrs

    def get_delivery_label(self, obj):
        return obj.get_delivery_display() if obj.delivery else ""

    def create(self, validated_data):
        line = super().create(validated_data)
        log_change(
            actor=self.context["request"].user,
            entity_type="order_line",
            entity_id=line.id,
            field="line",
            field_label="Позиция",
            old_value="",
            new_value=f"{line.name}: {format_money(line.price)} × {format_quantity_safe(line.quantity)}",
            order=line.order,
        )
        return line

    def update(self, instance, validated_data):
        before = line_snapshot(instance)
        line = super().update(instance, validated_data)
        log_diff(
            self.context["request"].user,
            "order_line",
            line.id,
            before,
            line_snapshot(line),
            LINE_LABELS,
            order=line.order,
        )
        return line


def format_quantity_safe(value):
    from .utils import format_quantity

    return format_quantity(value)


class AssignmentSerializer(serializers.ModelSerializer):
    assignee = StaffBriefSerializer(read_only=True)
    assignee_id = serializers.PrimaryKeyRelatedField(
        source="assignee",
        queryset=Assignment._meta.get_field("assignee").related_model.objects.all(),
        write_only=True,
        allow_null=True,
        required=False,
    )
    crew = NameIdSerializer(read_only=True)
    crew_id = serializers.PrimaryKeyRelatedField(
        source="crew",
        queryset=Crew.objects.all(),
        write_only=True,
        allow_null=True,
        required=False,
    )
    vehicle = NameIdSerializer(read_only=True)
    vehicle_id = serializers.PrimaryKeyRelatedField(
        source="vehicle",
        queryset=Vehicle.objects.all(),
        write_only=True,
        allow_null=True,
        required=False,
    )
    contractor = NameIdSerializer(read_only=True)
    contractor_id = serializers.PrimaryKeyRelatedField(
        source="contractor",
        queryset=Contractor.objects.all(),
        write_only=True,
        allow_null=True,
        required=False,
    )
    place = NameIdSerializer(read_only=True)
    place_id = serializers.PrimaryKeyRelatedField(
        source="place",
        queryset=Place.objects.all(),
        write_only=True,
        allow_null=True,
        required=False,
    )
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    kind_label = serializers.CharField(source="get_kind_display", read_only=True)
    accept_state_label = serializers.SerializerMethodField()
    task_brief = serializers.JSONField(read_only=True)
    order_number = serializers.CharField(source="order.number", read_only=True)
    acknowledge_overlap = serializers.BooleanField(write_only=True, required=False, default=False)
    conflicts = serializers.SerializerMethodField()

    class Meta:
        model = Assignment
        fields = [
            "id",
            "order",
            "order_number",
            "kind",
            "kind_label",
            "work_type",
            "assignee",
            "assignee_id",
            "crew",
            "crew_id",
            "vehicle",
            "vehicle_id",
            "contractor",
            "contractor_id",
            "place",
            "place_id",
            "planned_start",
            "planned_end",
            "actual_start",
            "actual_end",
            "status",
            "status_label",
            "accept_state",
            "accept_state_label",
            "sent_at",
            "contractor_responded_at",
            "task_brief",
            "comment",
            "overlap_acknowledged",
            "acknowledge_overlap",
            "conflicts",
        ]
        read_only_fields = [
            "order",
            "overlap_acknowledged",
            "kind",
            "accept_state",
            "sent_at",
            "contractor_responded_at",
            "task_brief",
        ]

    def get_accept_state_label(self, obj):
        if not obj.accept_state:
            return ""
        return obj.get_accept_state_display()

    def get_conflicts(self, obj):
        from .services import find_overlaps

        if obj.status == Assignment.Status.CANCELLED:
            return []
        return find_overlaps(
            obj.vehicle_id,
            obj.crew_id,
            obj.planned_start,
            obj.planned_end,
            exclude_id=obj.pk,
        )

    def validate(self, attrs):
        start = attrs.get("planned_start", getattr(self.instance, "planned_start", None))
        end = attrs.get("planned_end", getattr(self.instance, "planned_end", None))
        if start and end and end <= start:
            raise serializers.ValidationError({"planned_end": "Окончание должно быть позже начала."})
        actual_start = attrs.get("actual_start", getattr(self.instance, "actual_start", None))
        actual_end = attrs.get("actual_end", getattr(self.instance, "actual_end", None))
        if actual_start and actual_end and actual_end < actual_start:
            raise serializers.ValidationError(
                {"actual_end": "Фактическое окончание раньше фактического начала."}
            )
        work_type = attrs.get("work_type", getattr(self.instance, "work_type", ""))
        if not str(work_type).strip():
            raise serializers.ValidationError({"work_type": "Укажите тип работы."})
        return attrs

    def create(self, validated_data):
        validated_data.pop("acknowledge_overlap", None)
        return super().create(validated_data)

    def update(self, instance, validated_data):
        validated_data.pop("acknowledge_overlap", None)
        return super().update(instance, validated_data)


class PaymentSerializer(serializers.ModelSerializer):
    method_label = serializers.CharField(source="get_method_display", read_only=True)
    confirm_label = serializers.CharField(source="get_confirm_status_display", read_only=True)
    created_by = StaffBriefSerializer(read_only=True)
    confirmed_by = StaffBriefSerializer(read_only=True)
    download_url = serializers.SerializerMethodField()
    confirmation_file = serializers.FileField(write_only=True, required=False, allow_null=True)

    class Meta:
        model = Payment
        fields = [
            "id",
            "amount",
            "paid_on",
            "method",
            "method_label",
            "confirm_status",
            "confirm_label",
            "note",
            "awaiting_provider",
            "affects_balance",
            "reconciled",
            "reconciled_at",
            "reconciled_by",
            "confirmation_file",
            "download_url",
            "created_by",
            "confirmed_by",
            "created_at",
        ]
        read_only_fields = ["created_at", "awaiting_provider", "reconciled", "reconciled_at"]

    def get_download_url(self, obj):
        if not obj.confirmation_file:
            return None
        return f"/api/payments/{obj.id}/file/"

    affects_balance = serializers.SerializerMethodField()
    reconciled_by = StaffBriefSerializer(read_only=True)

    def get_affects_balance(self, obj):
        return not obj.awaiting_provider

    def validate(self, attrs):
        method = attrs.get("method", getattr(self.instance, "method", ""))
        file_in = attrs.get("confirmation_file")
        existing = getattr(self.instance, "confirmation_file", None)
        if method == Payment.Method.CASH and self.instance is None and not file_in:
            from .access import agent_only

            if not agent_only(self.context["request"].user):
                raise serializers.ValidationError({"confirmation_file": "Для наличных приложите фото чека."})
        if method == Payment.Method.CASH and self.instance is not None and file_in is None and not existing:
            pass
        return attrs

    def validate_amount(self, value):
        if value <= 0:
            raise serializers.ValidationError("Сумма должна быть больше нуля.")
        return value

    def create(self, validated_data):
        request = self.context["request"]
        validated_data["created_by"] = request.user
        method = validated_data.get("method")
        if method in Payment.CASHLESS:
            validated_data["awaiting_provider"] = True
            validated_data["confirm_status"] = Payment.Confirm.RECORDED
        else:
            validated_data["awaiting_provider"] = False
        if validated_data.get("confirm_status") == Payment.Confirm.CONFIRMED:
            validated_data["confirmed_by"] = request.user
        payment = super().create(validated_data)
        log_change(
            actor=request.user,
            entity_type="payment",
            entity_id=payment.id,
            field="payment",
            field_label="Оплата",
            old_value="",
            new_value=f"{format_money(payment.amount)} · {payment.get_confirm_status_display()}",
            order=payment.order,
        )
        return payment

    def update(self, instance, validated_data):
        request = self.context["request"]
        before_amount = format_money(instance.amount)
        before_status = instance.get_confirm_status_display()
        if (
            validated_data.get("confirm_status") == Payment.Confirm.CONFIRMED
            and instance.confirmed_by_id is None
        ):
            validated_data["confirmed_by"] = request.user
        payment = super().update(instance, validated_data)
        if format_money(payment.amount) != before_amount:
            log_change(
                actor=request.user,
                entity_type="payment",
                entity_id=payment.id,
                field="amount",
                field_label="Сумма оплаты",
                old_value=before_amount,
                new_value=format_money(payment.amount),
                order=payment.order,
            )
        if payment.get_confirm_status_display() != before_status:
            log_change(
                actor=request.user,
                entity_type="payment",
                entity_id=payment.id,
                field="confirm_status",
                field_label="Подтверждение оплаты",
                old_value=before_status,
                new_value=payment.get_confirm_status_display(),
                order=payment.order,
            )
        return payment


class DocumentSerializer(serializers.ModelSerializer):
    approval_label = serializers.CharField(source="get_approval_status_display", read_only=True)
    download_url = serializers.SerializerMethodField()
    file = serializers.FileField(write_only=True, required=False, allow_null=True)

    class Meta:
        model = Document
        fields = [
            "id",
            "doc_type",
            "number",
            "doc_date",
            "version",
            "file",
            "download_url",
            "approval_status",
            "approval_label",
            "is_test",
            "created_at",
        ]
        read_only_fields = ["created_at"]

    def get_download_url(self, obj):
        if not obj.file:
            return None
        return f"/api/documents/{obj.id}/file/"

    def validate_doc_type(self, value):
        if not value.strip():
            raise serializers.ValidationError("Укажите тип документа.")
        return value.strip()

    def validate_version(self, value):
        if value < 1:
            raise serializers.ValidationError("Версия начинается с 1.")
        return value


class TaskSerializer(serializers.ModelSerializer):
    kind_label = serializers.CharField(source="get_kind_display", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    assignee = StaffBriefSerializer(read_only=True)
    assignee_id = serializers.PrimaryKeyRelatedField(
        source="assignee",
        queryset=StaffTask._meta.get_field("assignee").related_model.objects.all(),
        write_only=True,
        allow_null=True,
        required=False,
    )
    appeal_number = serializers.CharField(source="appeal.number", read_only=True)
    order_number = serializers.CharField(source="order.number", read_only=True)

    class Meta:
        model = StaffTask
        fields = [
            "id",
            "title",
            "kind",
            "kind_label",
            "assignee",
            "assignee_id",
            "appeal",
            "appeal_number",
            "order",
            "order_number",
            "due_at",
            "status",
            "status_label",
            "is_test",
            "created_at",
        ]
        read_only_fields = ["created_at"]

    def validate_title(self, value):
        if not value.strip():
            raise serializers.ValidationError("Укажите название задачи.")
        return value.strip()


def _visible_match_orders(user, matches):
    from .access import visible_orders

    if not user or not getattr(user, "is_authenticated", False):
        matches["orders"] = []
        return matches
    allowed = set(visible_orders(user).values_list("id", flat=True))
    matches["orders"] = [row for row in matches.get("orders") or [] if row["id"] in allowed]
    return matches


class OrderSerializer(serializers.ModelSerializer):
    stage_label = serializers.SerializerMethodField()

    def get_stage_label(self, obj):
        return order_stage_label(obj)
    settlement_label = serializers.CharField(source="get_settlement_status_display", read_only=True)
    cancellation_label = serializers.CharField(source="get_cancellation_state_display", read_only=True)
    accepted_by = StaffBriefSerializer(read_only=True)
    cancellation_requested_by = StaffBriefSerializer(read_only=True)
    approval_label = serializers.CharField(source="get_approval_state_display", read_only=True)
    approved_by = StaffBriefSerializer(read_only=True)
    access = serializers.SerializerMethodField()
    appeal = AppealBriefSerializer(read_only=True)
    appeal_id = serializers.PrimaryKeyRelatedField(
        source="appeal",
        queryset=Appeal.objects.all(),
        write_only=True,
        allow_null=True,
        required=False,
    )
    deceased = DeceasedSerializer(read_only=True)
    deceased_id = serializers.PrimaryKeyRelatedField(
        source="deceased",
        queryset=Deceased.objects.all(),
        write_only=True,
        allow_null=True,
        required=False,
    )
    new_deceased_name = serializers.CharField(write_only=True, required=False, allow_blank=True)
    agent = StaffBriefSerializer(read_only=True)
    attracted_by = StaffBriefSerializer(read_only=True)
    agent_id = serializers.PrimaryKeyRelatedField(
        source="agent",
        queryset=Order._meta.get_field("agent").related_model.objects.all(),
        write_only=True,
        allow_null=True,
        required=False,
    )
    logistician = StaffBriefSerializer(read_only=True)
    logistician_id = serializers.PrimaryKeyRelatedField(
        source="logistician",
        queryset=Order._meta.get_field("logistician").related_model.objects.all(),
        write_only=True,
        allow_null=True,
        required=False,
    )
    direction = NameIdSerializer(read_only=True)
    direction_id = serializers.PrimaryKeyRelatedField(
        source="direction",
        queryset=ServiceDirection.objects.all(),
        write_only=True,
        allow_null=True,
        required=False,
    )
    morgue = PlaceBriefSerializer(read_only=True)
    morgue_id = serializers.PrimaryKeyRelatedField(
        source="morgue",
        queryset=Place.objects.filter(is_morgue=True),
        write_only=True,
        allow_null=True,
        required=False,
    )
    burial_place = PlaceBriefSerializer(read_only=True)
    burial_place_id = serializers.PrimaryKeyRelatedField(
        source="burial_place",
        queryset=Place.objects.filter(is_cemetery=True),
        write_only=True,
        allow_null=True,
        required=False,
    )
    birth_date = serializers.DateField(write_only=True, required=False, allow_null=True)
    death_date = serializers.DateField(write_only=True, required=False, allow_null=True)
    death_place = serializers.CharField(write_only=True, required=False, allow_blank=True, max_length=300)
    planned_place = NameIdSerializer(read_only=True)
    planned_place_id = serializers.PrimaryKeyRelatedField(
        source="planned_place",
        queryset=Place.objects.all(),
        write_only=True,
        allow_null=True,
        required=False,
    )
    customer_name = serializers.SerializerMethodField()
    customer_phone = serializers.SerializerMethodField()
    customer_contact_id = serializers.PrimaryKeyRelatedField(
        queryset=Contact.objects.all(),
        write_only=True,
        required=False,
        allow_null=True,
    )
    new_customer_name = serializers.CharField(write_only=True, required=False, allow_blank=True)
    new_customer_phone = serializers.CharField(write_only=True, required=False, allow_blank=True)
    burial_label = serializers.SerializerMethodField()
    origin_kind = serializers.CharField(required=False, allow_blank=True)
    origin_label = serializers.SerializerMethodField()
    pay_when_label = serializers.SerializerMethodField()
    pay_coverage_label = serializers.SerializerMethodField()
    payment_made_label = serializers.SerializerMethodField()
    related_order = serializers.SerializerMethodField()

    class Meta:
        model = Order
        fields = [
            "id",
            "number",
            "appeal",
            "appeal_id",
            "deceased",
            "deceased_id",
            "new_deceased_name",
            "agent",
            "agent_id",
            "attracted_by",
            "logistician",
            "logistician_id",
            "direction",
            "direction_id",
            "morgue",
            "morgue_id",
            "burial_place",
            "burial_place_id",
            "belongings_delivery_at",
            "farewell_departure_at",
            "birth_date",
            "death_place",
            "death_date",
            "planned_place",
            "planned_place_id",
            "planned_start",
            "planned_end",
            "actual_start",
            "actual_end",
            "agreed_cost",
            "discount_amount",
            "large_order",
            "approval_state",
            "approval_label",
            "approval_note",
            "approved_by",
            "approved_at",
            "access",
            "stage",
            "stage_label",
            "settlement_status",
            "settlement_label",
            "cancel_reason",
            "first_contact",
            "accepted_at",
            "accepted_by",
            "cancellation_state",
            "cancellation_label",
            "cancellation_reason",
            "cancellation_requested_at",
            "cancellation_requested_by",
            "comment",
            "checked_out",
            "editing_open",
            "is_test",
            "customer_name",
            "customer_phone",
            "deceased_name",
            "lines_total",
            "phone_withheld",
            "will_call_at",
            "assembled_at",
            "transport_marked_at",
            "phone_hidden",
            "customer_contact_id",
            "new_customer_name",
            "new_customer_phone",
            "burial_method",
            "burial_label",
            "client_email",
            "client_address",
            "route",
            "origin_kind",
            "origin_label",
            "pay_when",
            "pay_when_label",
            "pay_coverage",
            "pay_coverage_label",
            "payment_made_label",
            "related_order",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "number",
            "checked_out",
            "editing_open",
            "assembled_at",
            "transport_marked_at",
            "created_at",
            "updated_at",
            "approval_state",
            "approval_note",
            "approved_at",
            "accepted_at",
            "cancellation_state",
            "cancellation_reason",
            "cancellation_requested_at",
        ]

    def get_burial_label(self, obj):
        return obj.get_burial_method_display() if obj.burial_method else ""

    def get_origin_label(self, obj):
        return obj.get_origin_kind_display() if obj.origin_kind else ""

    def get_pay_when_label(self, obj):
        return obj.get_pay_when_display() if obj.pay_when else ""

    def get_pay_coverage_label(self, obj):
        return obj.get_pay_coverage_display() if obj.pay_coverage else ""

    def get_payment_made_label(self, obj):
        if obj.settlement_status == Order.Settlement.SETTLED:
            return "Оплата произведена"
        if obj.settlement_status == Order.Settlement.PARTIAL:
            return "Оплата произведена частично"
        return "Оплата не произведена"

    def get_related_order(self, obj):
        if not obj.related_order_id:
            return None
        number = (
            Order.objects.filter(pk=obj.related_order_id, deleted_at__isnull=True)
            .values_list("number", flat=True)
            .first()
        )
        if not number:
            return None
        return {"id": obj.related_order_id, "number": number}

    def get_customer_name(self, obj):
        for link in obj.order_contacts.all():
            if link.role == OrderContact.Role.CUSTOMER:
                return link.contact.full_name or link.contact.phone
        return ""

    def get_customer_phone(self, obj):
        for link in obj.order_contacts.all():
            if link.role == OrderContact.Role.CUSTOMER:
                return link.contact.phone
        return ""

    deceased_name = serializers.SerializerMethodField()
    lines_total = serializers.SerializerMethodField()

    def get_deceased_name(self, obj):
        if obj.deceased_id and obj.deceased:
            return obj.deceased.full_name
        return ""

    def get_lines_total(self, obj):
        from decimal import Decimal

        request = self.context.get("request")
        user = getattr(request, "user", None)
        if user is None or not sees_order_money(user, obj):
            return None
        total = sum((line.amount for line in obj.lines.all()), Decimal("0"))
        return format_money(total)

    phone_withheld = serializers.SerializerMethodField()
    will_call_at = serializers.SerializerMethodField()
    phone_hidden = serializers.SerializerMethodField()

    def get_phone_withheld(self, obj):
        if obj.phone_withheld:
            return True
        return bool(obj.appeal_id and obj.appeal and obj.appeal.phone_withheld)

    def get_will_call_at(self, obj):
        if obj.will_call_at:
            return obj.will_call_at
        if obj.appeal_id and obj.appeal and obj.appeal.will_call_at:
            return obj.appeal.will_call_at
        return None

    def get_phone_hidden(self, obj):
        request = self.context.get("request")
        user = getattr(request, "user", None)
        return bool(user and hides_customer_phone(user, order=obj, appeal=obj.appeal if obj.appeal_id else None))

    def validate(self, attrs):
        stage = attrs.get("stage", getattr(self.instance, "stage", Order.Stage.CREATED))
        reason = attrs.get("cancel_reason", getattr(self.instance, "cancel_reason", ""))
        if stage == Order.Stage.CANCELLED and not str(reason).strip():
            raise serializers.ValidationError({"cancel_reason": "Укажите причину отмены."})
        start = attrs.get("planned_start", getattr(self.instance, "planned_start", None))
        end = attrs.get("planned_end", getattr(self.instance, "planned_end", None))
        if start and end and end < start:
            raise serializers.ValidationError({"planned_end": "Плановое окончание раньше начала."})
        delivery = attrs.get("belongings_delivery_at", getattr(self.instance, "belongings_delivery_at", None))
        farewell = attrs.get("farewell_departure_at", getattr(self.instance, "farewell_departure_at", None))
        if delivery and farewell and farewell < delivery:
            raise serializers.ValidationError(
                {"farewell_departure_at": "Отъезд на прощание раньше доставки принадлежностей."}
            )
        birth = attrs.get("birth_date", getattr(getattr(self.instance, "deceased", None), "birth_date", None))
        death = attrs.get("death_date", getattr(getattr(self.instance, "deceased", None), "death_date", None))
        if birth and death and death < birth:
            raise serializers.ValidationError({"death_date": "Дата смерти раньше даты рождения."})
        actual_start = attrs.get("actual_start", getattr(self.instance, "actual_start", None))
        actual_end = attrs.get("actual_end", getattr(self.instance, "actual_end", None))
        if actual_start and actual_end and actual_end < actual_start:
            raise serializers.ValidationError(
                {"actual_end": "Фактическое окончание раньше фактического начала."}
            )
        if attrs.get("agreed_cost") is not None and attrs.get("agreed_cost") < 0:
            raise serializers.ValidationError(
                {"agreed_cost": "Согласованная стоимость не может быть отрицательной."}
            )
        if attrs.get("discount_amount") is not None and attrs.get("discount_amount") < 0:
            raise serializers.ValidationError({"discount_amount": "Сумма скидки не может быть отрицательной."})
        return attrs

    def _pop_contact_fields(self, validated_data):
        return {
            "customer": validated_data.pop("customer_contact_id", None),
            "new_customer_name": validated_data.pop("new_customer_name", ""),
            "new_customer_phone": validated_data.pop("new_customer_phone", ""),
            "new_deceased_name": validated_data.pop("new_deceased_name", ""),
            "birth_date": validated_data.pop("birth_date", None),
            "death_date": validated_data.pop("death_date", None),
            "death_place": validated_data.pop("death_place", None),
            "death_place_set": "death_place" in self.initial_data,
        }

    def _apply_deceased_dates(self, order, extra):
        birth = extra.get("birth_date")
        death = extra.get("death_date")
        place_set = extra.get("death_place_set")
        if birth is None and death is None and not place_set:
            return
        if order.deceased_id is None:
            raise serializers.ValidationError("Сначала укажите ФИО покойного, затем даты.")
        deceased = order.deceased
        fields = ["updated_at"]
        if birth is not None:
            deceased.birth_date = birth
            fields.append("birth_date")
        if death is not None:
            deceased.death_date = death
            fields.append("death_date")
        if place_set:
            deceased.death_place = str(extra.get("death_place") or "").strip()[:300]
            fields.append("death_place")
        if deceased.birth_date and deceased.death_date and deceased.death_date < deceased.birth_date:
            raise serializers.ValidationError({"death_date": "Дата смерти раньше даты рождения."})
        deceased.save(update_fields=fields)

    def _apply_party(self, order, extra):
        name = (extra.get("new_customer_name") or "").strip()
        phone = (extra.get("new_customer_phone") or "").strip()
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if phone and user and hides_customer_phone(user, order=order, appeal=order.appeal if order.appeal_id else None):
            from rest_framework.exceptions import PermissionDenied

            raise PermissionDenied("Номер телефона заказчика агенту не передаётся.")
        if name or phone:
            link = (
                order.order_contacts.filter(role=OrderContact.Role.CUSTOMER)
                .select_related("contact")
                .first()
            )
            if link is None:
                contact = Contact.objects.create(
                    full_name=name,
                    phone=phone,
                    is_test=order.is_test,
                    created_by=self.context["request"].user,
                )
                OrderContact.objects.create(
                    order=order,
                    contact=contact,
                    role=OrderContact.Role.CUSTOMER,
                )
            else:
                contact = link.contact
                if name:
                    contact.full_name = name
                if phone:
                    contact.phone = phone
                contact.save()
        deceased_name = (extra.get("new_deceased_name") or "").strip()
        if deceased_name:
            if order.deceased_id:
                order.deceased.full_name = deceased_name
                order.deceased.save(update_fields=["full_name", "updated_at"])
            else:
                order.deceased = Deceased.objects.create(
                    full_name=deceased_name,
                    is_test=order.is_test,
                )
                order.save(update_fields=["deceased", "updated_at"])
        self._apply_deceased_dates(order, extra)

    def create(self, validated_data):
        extra = self._pop_contact_fields(validated_data)
        first_contact = validated_data.get("first_contact", "")
        user = self.context["request"].user
        appeal = validated_data.get("appeal")
        agent = validated_data.get("agent")
        if has(user, Cap.ORDERS_OWN) and not has(user, Cap.ORDERS_ALL):
            agent = user
            if appeal is not None and appeal.agent_id not in (None, user.id):
                raise PermissionDenied("Заказ создаётся только из своего обращения.")
            if appeal is not None and appeal.agent_id is None:
                accept_appeal(appeal, user)
            if appeal is None:
                appeal = open_agent_order_appeal(
                    user,
                    customer=extra["customer"],
                    person_name=extra["new_customer_name"],
                    phone=extra["new_customer_phone"],
                    summary=validated_data.get("comment", ""),
                    is_test=validated_data.get("is_test", False),
                )
        order = create_order(
            actor=user,
            appeal=appeal,
            agent=agent,
            logistician=validated_data.get("logistician"),
            direction=validated_data.get("direction"),
            planned_place=validated_data.get("planned_place"),
            planned_start=validated_data.get("planned_start"),
            planned_end=validated_data.get("planned_end"),
            comment=validated_data.get("comment", ""),
            is_test=validated_data.get("is_test", False),
            customer=extra["customer"],
            new_customer_name=extra["new_customer_name"],
            new_customer_phone=extra["new_customer_phone"],
            deceased=validated_data.get("deceased"),
            new_deceased_name=extra["new_deceased_name"],
        )
        if "burial_place" in validated_data and order.burial_place_id != getattr(validated_data["burial_place"], "id", None):
            order.burial_place = validated_data["burial_place"]
            order.save(update_fields=["burial_place", "updated_at"])
        if first_contact:
            order.first_contact = first_contact
            order.save(update_fields=["first_contact", "updated_at"])
        return order

    def get_access(self, obj):
        from .access import order_access

        request = self.context.get("request")
        user = getattr(request, "user", None)
        return order_access(user, obj)

    def to_representation(self, instance):
        from .access import has, Cap, sees_order_money

        data = super().to_representation(instance)
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if user is None or not sees_order_money(user, instance):
            data["agreed_cost"] = None
            data["discount_amount"] = None
            if "payments" in data:
                data["payments"] = []
            if "totals" in data:
                data["totals"] = None
        if user is None or not sees_order_money(user, instance):
            data["settlement_status"] = None
            data["settlement_label"] = None
            data["payment_made_label"] = None
            if isinstance(data.get("close_hints"), dict):
                data["close_hints"]["settlement_status"] = None
                data["close_hints"]["settlement_label"] = None
        if data.get("phone_hidden"):
            data["customer_phone"] = ""
            data["customer_name"] = scrub_phones(data.get("customer_name") or "")
            data["comment"] = scrub_phones(data.get("comment") or "")
            data["first_contact"] = scrub_phones(data.get("first_contact") or "")
            for row in data.get("contacts") or []:
                contact = row.get("contact") if isinstance(row, dict) else None
                if isinstance(contact, dict):
                    contact["phone"] = ""
                    contact["extra_contacts"] = ""
                    contact["possible_matches"] = {"appeals": [], "contacts": []}
                    for appeal in contact.get("appeals") or []:
                        if isinstance(appeal, dict):
                            appeal["phone"] = ""
        return data

    def update(self, instance, validated_data):
        from .services import sync_approval

        extra = self._pop_contact_fields(validated_data)
        discount_before = instance.discount_amount
        large_before = instance.large_order
        before = order_snapshot(instance)
        order = super().update(instance, validated_data)
        self._apply_party(order, extra)
        sync_approval(order, discount_before, large_before)
        log_diff(
            self.context["request"].user,
            "order",
            order.id,
            before,
            order_snapshot(order),
            ORDER_LABELS,
            appeal=order.appeal,
            order=order,
        )
        return order


class OrderDetailSerializer(OrderSerializer):
    lines = OrderLineSerializer(many=True, read_only=True)
    contacts = OrderContactSerializer(source="order_contacts", many=True, read_only=True)
    assignments = AssignmentSerializer(many=True, read_only=True)
    payments = PaymentSerializer(many=True, read_only=True)
    documents = DocumentSerializer(many=True, read_only=True)
    tasks = TaskSerializer(many=True, read_only=True)
    totals = serializers.SerializerMethodField()
    close_hints = serializers.SerializerMethodField()
    change_requests = serializers.SerializerMethodField()

    class Meta(OrderSerializer.Meta):
        fields = OrderSerializer.Meta.fields + [
            "lines",
            "contacts",
            "assignments",
            "payments",
            "documents",
            "tasks",
            "totals",
            "close_hints",
            "change_requests",
        ]

    def get_change_requests(self, obj):
        return [
            {
                "id": row.id,
                "text": row.text,
                "state": row.state,
                "state_label": row.get_state_display(),
                "author_name": display_user(row.author),
                "created_at": row.created_at,
            }
            for row in obj.change_requests.select_related("author").order_by("-id")
        ]

    def get_totals(self, obj):
        from decimal import Decimal

        from .utils import money

        lines_total = sum((line.amount for line in obj.lines.all()), Decimal("0"))
        confirmed = sum(
            (
                payment.amount
                for payment in obj.payments.all()
                if payment.confirm_status == Payment.Confirm.CONFIRMED
            ),
            Decimal("0"),
        )
        recorded = sum((payment.amount for payment in obj.payments.all()), Decimal("0"))
        paid = sum(
            (payment.amount for payment in obj.payments.all() if not payment.awaiting_provider),
            Decimal("0"),
        )
        remainder = money(lines_total - paid)
        return {
            "lines_total": format_money(lines_total),
            "paid": format_money(paid),
            "confirmed_payments": format_money(confirmed),
            "recorded_payments": format_money(recorded),
            "remainder": format_money(remainder),
        }

    def get_close_hints(self, obj):
        unfinished = [
            {
                "id": item.id,
                "work_type": item.work_type,
                "status": item.status,
                "status_label": item.get_status_display(),
            }
            for item in obj.assignments.all()
            if item.status == Assignment.Status.PLANNED
        ]
        return {
            "unfinished_assignments": unfinished,
            "settlement_status": obj.settlement_status,
            "settlement_label": obj.get_settlement_status_display(),
            "act_attached": any("акт" in document.doc_type.lower() for document in obj.documents.all()),
        }


class FunnelSerializer(serializers.ModelSerializer):
    source = NameIdSerializer(read_only=True)
    source_id = serializers.PrimaryKeyRelatedField(
        source="source",
        queryset=AppealSource.objects.all(),
        write_only=True,
        allow_null=True,
        required=False,
    )

    class Meta:
        model = Funnel
        fields = ["id", "name", "source", "source_id", "is_default", "is_test", "created_at"]
        read_only_fields = ["created_at"]

    def validate(self, attrs):
        name = attrs.get("name", getattr(self.instance, "name", ""))
        if not str(name).strip():
            raise serializers.ValidationError({"name": "Укажите название воронки."})
        attrs["name"] = str(name).strip()
        source = attrs.get("source", getattr(self.instance, "source", None))
        is_default = attrs.get("is_default", getattr(self.instance, "is_default", False))
        if source is None and not is_default:
            raise serializers.ValidationError("Укажите сайт или отметьте воронку как общую.")
        others = Funnel.objects.all()
        if self.instance is not None:
            others = others.exclude(pk=self.instance.pk)
        if source is not None and others.filter(source=source).exists():
            raise serializers.ValidationError({"source_id": "Для этого сайта воронка уже есть."})
        if is_default and others.filter(is_default=True).exists():
            raise serializers.ValidationError({"is_default": "Общая воронка уже есть."})
        return attrs


class DealSerializer(serializers.ModelSerializer):
    stage_label = serializers.CharField(source="get_stage_display", read_only=True)
    outcome_label = serializers.SerializerMethodField()
    funnel = NameIdSerializer(read_only=True)
    funnel_id = serializers.PrimaryKeyRelatedField(
        source="funnel",
        queryset=Funnel.objects.all(),
        write_only=True,
        required=False,
        allow_null=True,
    )
    contact = ContactBriefSerializer(read_only=True)
    contact_id = serializers.PrimaryKeyRelatedField(
        source="contact",
        queryset=Contact.objects.all(),
        write_only=True,
        allow_null=True,
        required=False,
    )
    company = NameIdSerializer(read_only=True)
    company_id = serializers.PrimaryKeyRelatedField(
        source="company",
        queryset=Company.objects.all(),
        write_only=True,
        allow_null=True,
        required=False,
    )
    source = NameIdSerializer(read_only=True)
    source_id = serializers.PrimaryKeyRelatedField(
        source="source",
        queryset=AppealSource.objects.all(),
        write_only=True,
        allow_null=True,
        required=False,
    )
    appeal = AppealBriefSerializer(read_only=True)
    appeal_id = serializers.PrimaryKeyRelatedField(
        source="appeal",
        queryset=Appeal.objects.all(),
        write_only=True,
        allow_null=True,
        required=False,
    )
    agent = StaffBriefSerializer(read_only=True)
    agent_id = serializers.PrimaryKeyRelatedField(
        source="agent",
        queryset=Deal._meta.get_field("agent").related_model.objects.all(),
        write_only=True,
        allow_null=True,
        required=False,
    )

    class Meta:
        model = Deal
        fields = [
            "id",
            "number",
            "title",
            "funnel",
            "funnel_id",
            "contact",
            "contact_id",
            "company",
            "company_id",
            "source",
            "source_id",
            "appeal",
            "appeal_id",
            "agent",
            "agent_id",
            "stage",
            "stage_label",
            "outcome",
            "outcome_label",
            "is_test",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["number", "created_at", "updated_at"]

    def get_outcome_label(self, obj):
        return obj.get_outcome_display() if obj.outcome else ""

    def validate(self, attrs):
        stage = attrs.get("stage", getattr(self.instance, "stage", Deal.Stage.NEW))
        outcome = attrs.get("outcome", getattr(self.instance, "outcome", ""))
        agent = attrs.get("agent", getattr(self.instance, "agent", None))
        if stage == Deal.Stage.CLOSED and outcome not in {Deal.Outcome.SUCCESS, Deal.Outcome.FAILURE}:
            raise serializers.ValidationError({"outcome": "Укажите исход: успех или провал."})
        if stage != Deal.Stage.CLOSED:
            attrs["outcome"] = ""
        if stage == Deal.Stage.HANDED and agent is None:
            raise serializers.ValidationError({"agent_id": "Укажите агента, которому передана сделка."})
        appeal = attrs.get("appeal", getattr(self.instance, "appeal", None))
        if appeal is not None:
            taken = Deal.objects.filter(appeal=appeal)
            if self.instance is not None:
                taken = taken.exclude(pk=self.instance.pk)
            if taken.exists():
                raise serializers.ValidationError({"appeal_id": "По этому обращению сделка уже есть."})
        return attrs

    def to_representation(self, instance):
        data = super().to_representation(instance)
        request = self.context.get("request")
        user = getattr(request, "user", None)
        appeal = instance.appeal if instance.appeal_id else None
        if user and hides_customer_phone(user, appeal=appeal):
            data["title"] = scrub_phones(data.get("title") or "")
        return data


class CallSerializer(serializers.ModelSerializer):
    direction_label = serializers.CharField(source="get_direction_display", read_only=True)
    source = NameIdSerializer(read_only=True)
    source_id = serializers.PrimaryKeyRelatedField(
        source="source",
        queryset=AppealSource.objects.all(),
        write_only=True,
        allow_null=True,
        required=False,
    )
    contact = ContactBriefSerializer(read_only=True)
    contact_id = serializers.PrimaryKeyRelatedField(
        source="contact",
        queryset=Contact.objects.all(),
        write_only=True,
        allow_null=True,
        required=False,
    )
    appeal = AppealBriefSerializer(read_only=True)
    appeal_id = serializers.PrimaryKeyRelatedField(
        source="appeal",
        queryset=Appeal.objects.all(),
        write_only=True,
        allow_null=True,
        required=False,
    )
    recording = serializers.FileField(write_only=True, required=False, allow_null=True)
    download_url = serializers.SerializerMethodField()
    created_by = StaffBriefSerializer(read_only=True)
    started_at = serializers.DateTimeField(required=False, allow_null=True)

    class Meta:
        model = Call
        fields = [
            "id",
            "direction",
            "direction_label",
            "phone",
            "person_name",
            "started_at",
            "duration_seconds",
            "source",
            "source_id",
            "contact",
            "contact_id",
            "appeal",
            "appeal_id",
            "note",
            "recording",
            "download_url",
            "is_test",
            "created_by",
            "created_at",
        ]
        read_only_fields = ["created_at"]

    def get_download_url(self, obj):
        if not obj.recording:
            return None
        return f"/api/calls/{obj.id}/file/"

    def validate_phone(self, value):
        if not str(value).strip():
            raise serializers.ValidationError("Укажите телефон.")
        return str(value).strip()

    def validate(self, attrs):
        if self.instance is None and not attrs.get("started_at"):
            attrs["started_at"] = timezone.now()
        return attrs
