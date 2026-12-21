from django.conf import settings
from django.db import models

from .utils import normalize_phone


class LiveAppealManager(models.Manager):
    def get_queryset(self):
        return super().get_queryset().filter(deleted_at__isnull=True)


class StaffRole(models.Model):
    """Роль сотрудника. У сотрудника может быть несколько ролей, их права складываются."""

    class Code(models.TextChoices):
        SUPERADMIN = "superadmin", "Суперадминистратор"
        DIRECTOR = "director", "Директор"
        DISPATCHER = "dispatcher", "Диспетчер"
        ADMIN_LOGISTICIAN = "admin_logistician", "Администратор-логист"
        AGENT = "agent", "Агент"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="staff_roles",
    )
    role = models.CharField(max_length=32, choices=Code.choices)

    class Meta:
        unique_together = [("user", "role")]
        verbose_name = "роль сотрудника"
        verbose_name_plural = "роли сотрудников"

    def __str__(self):
        return f"{self.user_id}:{self.role}"


class StaffProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="staff_profile",
    )
    region = models.CharField("регион", max_length=200, blank=True)
    specialization = models.CharField("специализация", max_length=200, blank=True)
    phone = models.CharField("телефон", max_length=64, blank=True)
    personnel_number = models.CharField("табельный номер", max_length=32, blank=True)

    class Meta:
        verbose_name = "карточка сотрудника"
        verbose_name_plural = "карточки сотрудников"

    def __str__(self):
        return self.region or self.specialization or f"Сотрудник {self.user_id}"


class TimeStamped(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class AppealSource(TimeStamped):
    name = models.CharField("название", max_length=200)
    is_test = models.BooleanField("тестовая запись", default=False)

    class Meta:
        ordering = ["name"]
        verbose_name = "источник обращения"
        verbose_name_plural = "источники обращений"

    def __str__(self):
        return self.name


class ServiceDirection(TimeStamped):
    name = models.CharField("название", max_length=200)
    is_test = models.BooleanField("тестовая запись", default=False)

    class Meta:
        ordering = ["name"]
        verbose_name = "направление услуги"
        verbose_name_plural = "направления услуг"

    def __str__(self):
        return self.name


class Place(TimeStamped):
    name = models.CharField("название", max_length=200)
    address = models.CharField("адрес", max_length=400, blank=True)
    is_morgue = models.BooleanField("морг", default=False)
    is_cemetery = models.BooleanField("место погребения", default=False)
    is_test = models.BooleanField("тестовая запись", default=False)

    class Meta:
        ordering = ["name"]
        verbose_name = "место"
        verbose_name_plural = "места"

    def __str__(self):
        return self.name


class Vehicle(TimeStamped):
    name = models.CharField("название", max_length=200)
    plate = models.CharField("номер", max_length=32, blank=True)
    is_test = models.BooleanField("тестовая запись", default=False)

    class Meta:
        ordering = ["name"]
        verbose_name = "транспорт"
        verbose_name_plural = "транспорт"

    def __str__(self):
        return self.name


class Crew(TimeStamped):
    name = models.CharField("название", max_length=200)
    is_test = models.BooleanField("тестовая запись", default=False)

    class Meta:
        ordering = ["name"]
        verbose_name = "бригада"
        verbose_name_plural = "бригады"

    def __str__(self):
        return self.name


class Contractor(TimeStamped):
    name = models.CharField("название", max_length=200)
    phone = models.CharField("телефон", max_length=64, blank=True)
    note = models.TextField("заметка", blank=True)
    code = models.CharField("код передачи", max_length=32, unique=True, null=True, blank=True)
    is_test = models.BooleanField("тестовая запись", default=False)

    class Meta:
        ordering = ["name"]
        verbose_name = "подрядчик"
        verbose_name_plural = "подрядчики"

    def __str__(self):
        return self.name


class CatalogSection(TimeStamped):
    name = models.CharField("раздел", max_length=200)
    sort_order = models.PositiveIntegerField("порядок", default=0)

    class Meta:
        ordering = ["sort_order", "name"]
        verbose_name = "раздел каталога"
        verbose_name_plural = "разделы каталога"

    def __str__(self):
        return self.name


class CatalogGroup(TimeStamped):
    section = models.ForeignKey(
        CatalogSection,
        on_delete=models.CASCADE,
        related_name="groups",
        verbose_name="раздел",
    )
    name = models.CharField("категория", max_length=200)
    sort_order = models.PositiveIntegerField("порядок", default=0)

    class Meta:
        ordering = ["sort_order", "name"]
        verbose_name = "категория каталога"
        verbose_name_plural = "категории каталога"

    def __str__(self):
        return self.name


class Product(TimeStamped):
    section = models.ForeignKey(
        CatalogSection,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="products",
        verbose_name="раздел",
    )
    group = models.ForeignKey(
        "CatalogGroup",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="products",
        verbose_name="категория",
    )
    sku = models.CharField("артикул", max_length=64, blank=True, default="")
    name = models.CharField("наименование", max_length=200)
    unit = models.CharField("единица", max_length=32, blank=True)
    image = models.CharField("фото", max_length=300, blank=True, default="")
    default_price = models.DecimalField(
        "цена по справочнику",
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
    )
    options = models.JSONField("выбор цвета, длины и полноты", default=dict, blank=True)
    is_hidden = models.BooleanField("скрыт в каталоге", default=False)
    is_test = models.BooleanField("тестовая запись", default=False)

    class Meta:
        ordering = ["name"]
        verbose_name = "товар или услуга"
        verbose_name_plural = "товары и услуги"
        constraints = [
            models.UniqueConstraint(fields=["sku"], condition=~models.Q(sku=""), name="uniq_product_sku"),
        ]

    def __str__(self):
        return self.name


class Company(TimeStamped):
    name = models.CharField("название", max_length=300)
    phone = models.CharField("телефон", max_length=64, blank=True)
    phone_normalized = models.CharField(max_length=32, blank=True, db_index=True)
    note = models.TextField("заметка", blank=True)
    source = models.ForeignKey(
        AppealSource,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="companies",
        verbose_name="источник",
    )
    is_test = models.BooleanField("тестовая запись", default=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="companies_created",
    )

    class Meta:
        ordering = ["name"]
        verbose_name = "компания"
        verbose_name_plural = "компании"

    def save(self, *args, **kwargs):
        self.phone_normalized = normalize_phone(self.phone)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class Contact(TimeStamped):
    class Preferred(models.TextChoices):
        PHONE = "phone", "Телефон"
        MESSENGER = "messenger", "Мессенджер"
        EMAIL = "email", "Почта"
        ANY = "any", "Любой"

    full_name = models.CharField("ФИО", max_length=300, blank=True)
    phone = models.CharField("телефон", max_length=64, blank=True)
    phone_normalized = models.CharField(max_length=32, blank=True, db_index=True)
    extra_contacts = models.TextField("дополнительные контакты", blank=True)
    company = models.ForeignKey(
        Company,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="contacts",
        verbose_name="компания",
    )
    source = models.ForeignKey(
        AppealSource,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="contacts",
        verbose_name="источник",
    )
    preferred_channel = models.CharField(
        "предпочтительный способ связи",
        max_length=32,
        choices=Preferred.choices,
        default=Preferred.PHONE,
    )
    is_test = models.BooleanField("тестовая запись", default=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="contacts_created",
    )

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "контакт"
        verbose_name_plural = "контакты"

    def save(self, *args, **kwargs):
        self.phone_normalized = normalize_phone(self.phone)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.full_name or self.phone or f"Контакт {self.pk}"


class Deceased(TimeStamped):
    full_name = models.CharField("ФИО", max_length=300)
    birth_date = models.DateField("дата рождения", null=True, blank=True)
    death_date = models.DateField("дата смерти", null=True, blank=True)
    death_place = models.CharField("место смерти", max_length=300, blank=True)
    is_test = models.BooleanField("тестовая запись", default=False)

    class Meta:
        ordering = ["full_name"]
        verbose_name = "усопший"
        verbose_name_plural = "усопшие"

    def __str__(self):
        return self.full_name


class Appeal(TimeStamped):
    class Channel(models.TextChoices):
        CALL = "call", "Звонок"
        VISIT = "visit", "Визит"
        SITE = "site", "Сайт"
        OTHER = "other", "Другое"

    class Status(models.TextChoices):
        NEW = "new", "Новое"
        IN_PROGRESS = "in_progress", "В работе"
        ORDER_CREATED = "order_created", "Заказ создан"
        REFUSED = "refused", "Отказ"
        CANCELLED = "cancelled", "Отмена"
        DUPLICATE = "duplicate", "Дубль"

    number = models.CharField("номер", max_length=32, unique=True)
    channel = models.CharField(
        "канал",
        max_length=16,
        choices=Channel.choices,
        default=Channel.CALL,
    )
    source = models.ForeignKey(
        AppealSource,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="appeals",
        verbose_name="источник",
    )
    phone = models.CharField("телефон", max_length=64, blank=True)
    phone_normalized = models.CharField(max_length=32, blank=True, db_index=True)
    person_name = models.CharField("имя", max_length=300, blank=True)
    summary = models.TextField("суть запроса", blank=True)
    dispatcher = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="dispatched_appeals",
        verbose_name="диспетчер",
    )
    agent = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="agent_appeals",
        verbose_name="агент",
    )
    status = models.CharField(
        "статус",
        max_length=32,
        choices=Status.choices,
        default=Status.NEW,
    )
    next_step = models.CharField("следующий шаг", max_length=300, blank=True)
    task_due = models.DateTimeField("дата задачи", null=True, blank=True)
    reason = models.TextField("причина отказа или отмены", blank=True)
    duplicate_of = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="duplicates",
        verbose_name="исходное обращение",
    )
    phone_withheld = models.BooleanField("телефон скрыт от агента", default=False)
    will_call_at = models.DateTimeField("агент нажал «Позвонит»", null=True, blank=True)
    is_repeat = models.BooleanField("повторное обращение", default=False)
    recommender = models.ForeignKey(
        "Contact",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="recommended_appeals",
        verbose_name="рекомендатель",
    )
    attracted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="attracted_appeals",
        verbose_name="привлекатель",
    )
    assigned_at = models.DateTimeField("когда назначили агента", null=True, blank=True)
    accepted_at = models.DateTimeField("когда агент принял заявку", null=True, blank=True)
    morgue = models.ForeignKey(
        "Place",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="morgue_appeals",
        verbose_name="морг",
    )
    burial_place = models.ForeignKey(
        "Place",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="burial_appeals",
        verbose_name="место погребения",
    )
    reply_token = models.CharField("код переписки", max_length=64, unique=True, null=True, blank=True)
    messenger = models.CharField("мессенджер", max_length=16, blank=True)
    external_chat_id = models.CharField("чат мессенджера", max_length=64, blank=True)
    external_user_id = models.CharField("пользователь мессенджера", max_length=64, blank=True)
    external_chat_type = models.CharField("тип чата", max_length=16, blank=True)
    is_test = models.BooleanField("тестовая запись", default=False)
    deleted_at = models.DateTimeField("когда скрыли", null=True, blank=True)
    deleted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="appeals_hidden",
        verbose_name="кто скрыл",
    )

    objects = LiveAppealManager()
    all_objects = models.Manager()

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "обращение"
        verbose_name_plural = "обращения"

    def save(self, *args, **kwargs):
        self.phone_normalized = normalize_phone(self.phone)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.number


class Order(TimeStamped):
    class Stage(models.TextChoices):
        CREATED = "created", "Создан"
        HANDED_TO_AGENT = "handed_to_agent", "Передан агенту"
        IN_WORK = "in_work", "В работе"
        PAID = "paid", "Оплачен"
        HANDED_TO_CONTRACTORS = "handed_to_contractors", "Передан подрядчикам"
        SUPPLIED = "supplied", "Товары доставлены, транспорт назначен"
        COMPLETED = "completed", "Выполнен"
        CANCELLED = "cancelled", "Отменён"

    class Settlement(models.TextChoices):
        OPEN = "open", "Не оплачено"
        PARTIAL = "partial", "Частично"
        SETTLED = "settled", "Оплачено"

    number = models.CharField("номер", max_length=32, unique=True)
    appeal = models.ForeignKey(
        Appeal,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="orders",
        verbose_name="обращение",
    )
    deceased = models.ForeignKey(
        Deceased,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="orders",
        verbose_name="усопший",
    )
    agent = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="agent_orders",
        verbose_name="агент",
    )
    attracted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="attracted_orders",
        verbose_name="привлекатель",
    )
    logistician = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="logistic_orders",
        verbose_name="администратор-логист",
    )
    direction = models.ForeignKey(
        ServiceDirection,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="orders",
        verbose_name="направление услуги",
    )
    planned_start = models.DateTimeField("плановое начало", null=True, blank=True)
    planned_end = models.DateTimeField("плановое окончание", null=True, blank=True)
    morgue = models.ForeignKey(
        Place,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="morgue_orders",
        verbose_name="морг",
    )
    burial_place = models.ForeignKey(
        Place,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="burial_orders",
        verbose_name="место погребения",
    )
    belongings_delivery_at = models.DateTimeField("доставка принадлежностей", null=True, blank=True)
    farewell_departure_at = models.DateTimeField("отъезд на прощание", null=True, blank=True)
    planned_place = models.ForeignKey(
        Place,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="planned_orders",
        verbose_name="плановое место",
    )
    actual_start = models.DateTimeField("фактическое начало", null=True, blank=True)
    actual_end = models.DateTimeField("фактическое окончание", null=True, blank=True)
    agreed_cost = models.DecimalField(
        "согласованная стоимость",
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
    )
    discount_amount = models.DecimalField(
        "сумма скидки",
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
    )
    large_order = models.BooleanField("крупный заказ", default=False)

    class Approval(models.TextChoices):
        NONE = "none", "Не требуется"
        PENDING = "pending", "На утверждении"
        APPROVED = "approved", "Утверждено"
        REJECTED = "rejected", "Не утверждено"

    approval_state = models.CharField(
        "утверждение",
        max_length=32,
        choices=Approval.choices,
        default=Approval.NONE,
    )
    approval_note = models.TextField("комментарий к утверждению", blank=True)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="orders_approved",
        verbose_name="кто утвердил",
    )
    approved_at = models.DateTimeField("когда утвердили", null=True, blank=True)
    stage = models.CharField(
        "этап",
        max_length=32,
        choices=Stage.choices,
        default=Stage.CREATED,
    )
    settlement_status = models.CharField(
        "статус расчётов",
        max_length=32,
        choices=Settlement.choices,
        default=Settlement.OPEN,
    )
    cancel_reason = models.TextField("причина отмены", blank=True)
    first_contact = models.TextField("первое общение", blank=True)
    checked_out = models.BooleanField("заказ оформлен", default=False)
    editing_open = models.BooleanField("открыт для правки директором", default=False)
    accepted_at = models.DateTimeField("когда приняли", null=True, blank=True)
    accepted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="orders_accepted",
        verbose_name="кто принял",
    )

    class CancelRequest(models.TextChoices):
        NONE = "none", "Нет запроса"
        PENDING = "pending", "Запрос на аннуляцию"
        REJECTED = "rejected", "Запрос отклонён"

    cancellation_state = models.CharField(
        "запрос на аннуляцию",
        max_length=32,
        choices=CancelRequest.choices,
        default=CancelRequest.NONE,
    )
    cancellation_reason = models.TextField("причина запроса", blank=True)
    cancellation_requested_at = models.DateTimeField("когда запросили аннуляцию", null=True, blank=True)
    cancellation_requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="orders_cancellation_requested",
        verbose_name="кто запросил аннуляцию",
    )
    deleted_at = models.DateTimeField("когда удалили", null=True, blank=True)
    deleted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="orders_deleted",
        verbose_name="кто удалил",
    )
    comment = models.TextField("комментарий", blank=True)

    class Burial(models.TextChoices):
        BURIAL = "burial", "погребение"
        CREMATION = "cremation", "кремация"
        CARGO = "cargo_200", "груз 200 - самолет"
        OTHER_CITY = "other_city_auto", "другой город - авто"

    class Origin(models.TextChoices):
        OWN = "own", "свой заказ"
        WALK_IN = "walk_in", "пешеход"
        COMPANY = "company", "заказ компании"

    class PayWhen(models.TextChoices):
        CASH = "cash", "наличные"
        CARD = "card", "карта"
        ONLINE = "online", "онлайн"
        SBP = "sbp", "СБП"

    class PayCoverage(models.TextChoices):
        PARTIAL = "partial", "Частичная"
        FULL = "full", "Полная"

    related_order = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="repeat_orders",
        verbose_name="связанный заказ",
    )
    burial_method = models.CharField("способ захоронения", max_length=32, choices=Burial.choices, blank=True)
    client_email = models.CharField("почта заказчика", max_length=200, blank=True)
    client_address = models.CharField("адрес заказчика", max_length=400, blank=True)
    route = models.CharField("маршрут", max_length=400, blank=True)
    origin_kind = models.CharField("источник заказа", max_length=32, choices=Origin.choices, blank=True)
    pay_when = models.CharField("способ оплаты", max_length=32, choices=PayWhen.choices, blank=True)
    pay_coverage = models.CharField("тип оплаты", max_length=16, choices=PayCoverage.choices, blank=True)
    phone_withheld = models.BooleanField("телефон скрыт от агента", default=False)
    will_call_at = models.DateTimeField("агент нажал «Позвонит»", null=True, blank=True)
    assembled_at = models.DateTimeField("заказ собран", null=True, blank=True)
    transport_marked_at = models.DateTimeField("транспорт назначен", null=True, blank=True)
    is_test = models.BooleanField("тестовая запись", default=False)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "заказ"
        verbose_name_plural = "заказы"

    def __str__(self):
        return self.number


class OrderContact(models.Model):
    class Role(models.TextChoices):
        CUSTOMER = "customer", "Заказчик"
        ADDITIONAL = "additional", "Дополнительный контакт"

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="order_contacts")
    contact = models.ForeignKey(Contact, on_delete=models.PROTECT, related_name="order_links")
    role = models.CharField(max_length=32, choices=Role.choices)

    class Meta:
        unique_together = [("order", "contact")]
        verbose_name = "контакт заказа"
        verbose_name_plural = "контакты заказа"

    def __str__(self):
        return f"{self.order_id}:{self.contact_id}:{self.role}"


class OrderLine(TimeStamped):
    class Status(models.TextChoices):
        PENDING = "pending", "Не начато"
        DONE = "done", "Выполнено"
        CANCELLED = "cancelled", "Отменено"

    class Delivery(models.TextChoices):
        PICKUP = "pickup", "самовывоз"
        DELIVERY = "delivery", "доставка"
        HEARSE = "hearse", "катафалк"
        EXTRA = "extra", "доп. транспорт"

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="lines")
    product = models.ForeignKey(
        Product,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="lines",
    )
    name = models.CharField("наименование", max_length=300)
    quantity = models.DecimalField("количество", max_digits=10, decimal_places=2)
    unit = models.CharField("единица", max_length=32, blank=True)
    price = models.DecimalField("цена", max_digits=12, decimal_places=2, default=0)
    contractor = models.ForeignKey(
        Contractor,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="lines",
        verbose_name="исполнитель или подрядчик",
    )
    status = models.CharField(
        "статус выполнения",
        max_length=32,
        choices=Status.choices,
        default=Status.PENDING,
    )
    delivery = models.CharField("доставка позиции", max_length=32, choices=Delivery.choices, blank=True)

    class Meta:
        ordering = ["id"]
        verbose_name = "позиция заказа"
        verbose_name_plural = "позиции заказа"

    @property
    def amount(self):
        from .utils import money

        return money(self.quantity * self.price)

    def __str__(self):
        return self.name


class Assignment(TimeStamped):
    class Status(models.TextChoices):
        PLANNED = "planned", "Запланировано"
        GOODS_DELIVERED = "goods_delivered", "Товар доставлен"
        TRANSPORT_ASSIGNED = "transport_assigned", "Транспорт назначен"
        DONE = "done", "Выполнено"
        CANCELLED = "cancelled", "Отменено"

    class Kind(models.TextChoices):
        WORK = "work", "Работа"
        GOODS = "goods", "Товары"
        TRANSPORT = "transport", "Транспорт"

    class Accept(models.TextChoices):
        PENDING = "pending", "Ждёт подтверждения"
        ACCEPTED = "accepted", "Подрядчик принял"
        REFUSED = "refused", "Отказ"

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="assignments")
    kind = models.CharField(
        "вид",
        max_length=32,
        choices=Kind.choices,
        default=Kind.WORK,
    )
    work_type = models.CharField("тип работы", max_length=200)
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="assignments",
        verbose_name="ответственный",
    )
    crew = models.ForeignKey(Crew, null=True, blank=True, on_delete=models.SET_NULL)
    vehicle = models.ForeignKey(Vehicle, null=True, blank=True, on_delete=models.SET_NULL)
    contractor = models.ForeignKey(Contractor, null=True, blank=True, on_delete=models.SET_NULL)
    place = models.ForeignKey(Place, null=True, blank=True, on_delete=models.SET_NULL)
    planned_start = models.DateTimeField("плановое начало", null=True, blank=True)
    planned_end = models.DateTimeField("плановое окончание", null=True, blank=True)
    actual_start = models.DateTimeField("фактическое начало", null=True, blank=True)
    actual_end = models.DateTimeField("фактическое окончание", null=True, blank=True)
    status = models.CharField(
        "статус",
        max_length=32,
        choices=Status.choices,
        default=Status.PLANNED,
    )
    comment = models.TextField("комментарий", blank=True)
    overlap_acknowledged = models.BooleanField("пересечение подтверждено", default=False)
    accept_state = models.CharField(
        "подтверждение подрядчика",
        max_length=32,
        choices=Accept.choices,
        blank=True,
        default="",
    )
    sent_at = models.DateTimeField("когда передали подрядчику", null=True, blank=True)
    contractor_responded_at = models.DateTimeField("когда подрядчик ответил", null=True, blank=True)
    reminder_sent_at = models.DateTimeField("когда напомнили логисту", null=True, blank=True)
    task_brief = models.JSONField("задание подрядчику", default=dict, blank=True)

    class Meta:
        ordering = ["planned_start", "id"]
        verbose_name = "задание"
        verbose_name_plural = "задания"

    def __str__(self):
        return f"{self.order_id}:{self.work_type}"


class Payment(TimeStamped):
    class Method(models.TextChoices):
        CASH = "cash", "Наличные"
        TERMINAL = "terminal", "Терминал"
        LINK = "link", "Ссылка"
        QR = "qr", "QR"
        CARD = "card", "Карта"
        TRANSFER = "transfer", "Перевод"
        OTHER = "other", "Другое"

    CASHLESS = frozenset({"terminal", "link", "qr", "card", "transfer"})

    class Confirm(models.TextChoices):
        RECORDED = "recorded", "Не подтверждена"
        CONFIRMED = "confirmed", "Подтверждена"

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="payments")
    amount = models.DecimalField("сумма", max_digits=12, decimal_places=2)
    paid_on = models.DateField("дата")
    method = models.CharField("способ", max_length=32, choices=Method.choices)
    confirm_status = models.CharField(
        "статус подтверждения",
        max_length=32,
        choices=Confirm.choices,
        default=Confirm.RECORDED,
    )
    note = models.CharField("заметка", max_length=300, blank=True)
    awaiting_provider = models.BooleanField("ждёт эквайринг", default=False)
    reconciled = models.BooleanField("сверено директором", default=False)
    reconciled_at = models.DateTimeField("когда сверили", null=True, blank=True)
    reconciled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="payments_reconciled",
    )
    confirmation_file = models.FileField(
        "подтверждающий документ",
        upload_to="payments/%Y/%m/",
        blank=True,
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="payments_created",
    )
    confirmed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="payments_confirmed",
    )

    class Meta:
        ordering = ["-paid_on", "-id"]
        verbose_name = "оплата"
        verbose_name_plural = "оплаты"

    def __str__(self):
        return f"{self.order_id}:{self.amount}"


class Complaint(TimeStamped):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="complaints", verbose_name="заказ")
    text = models.TextField("рекламация")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="complaints_written",
        verbose_name="кто записал",
    )
    is_test = models.BooleanField("тестовая запись", default=False)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "рекламация"
        verbose_name_plural = "рекламации"


class ClientRating(TimeStamped):
    order = models.OneToOneField(Order, on_delete=models.CASCADE, related_name="client_rating", verbose_name="заказ")
    score = models.PositiveSmallIntegerField("оценка")
    note = models.TextField("комментарий", blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="client_ratings_written",
        verbose_name="кто записал",
    )

    class Meta:
        verbose_name = "оценка клиента"
        verbose_name_plural = "оценки клиентов"


class Document(TimeStamped):
    class Approval(models.TextChoices):
        DRAFT = "draft", "Черновик"
        PENDING = "pending", "На согласовании"
        APPROVED = "approved", "Согласован"
        REJECTED = "rejected", "Отклонён"

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="documents")
    doc_type = models.CharField("тип", max_length=200)
    number = models.CharField("номер", max_length=64, blank=True)
    doc_date = models.DateField("дата", null=True, blank=True)
    version = models.PositiveIntegerField("версия", default=1)
    file = models.FileField(upload_to="documents/%Y/%m/", blank=True)
    approval_status = models.CharField(
        "статус согласования",
        max_length=32,
        choices=Approval.choices,
        default=Approval.DRAFT,
    )
    is_test = models.BooleanField("тестовая запись", default=False)

    class Meta:
        ordering = ["-doc_date", "-id"]
        verbose_name = "документ"
        verbose_name_plural = "документы"

    def __str__(self):
        return self.doc_type


class Notification(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications",
    )
    order = models.ForeignKey(
        "Order",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="notifications",
    )
    text = models.CharField(max_length=300)
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name = "уведомление"
        verbose_name_plural = "уведомления"

    def __str__(self):
        return self.text


class StaffTask(TimeStamped):
    class Kind(models.TextChoices):
        PROCESS = "process", "Обработка"
        CALLBACK = "callback", "Обратный звонок"
        OTHER = "other", "Другое"

    class Status(models.TextChoices):
        OPEN = "open", "Открыта"
        DONE = "done", "Выполнена"
        CANCELLED = "cancelled", "Отменена"

    title = models.CharField("название", max_length=300)
    kind = models.CharField(max_length=32, choices=Kind.choices, default=Kind.OTHER)
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="staff_tasks",
    )
    appeal = models.ForeignKey(
        Appeal,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="tasks",
    )
    order = models.ForeignKey(
        Order,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="tasks",
    )
    due_at = models.DateTimeField("срок", null=True, blank=True)
    status = models.CharField(
        max_length=32,
        choices=Status.choices,
        default=Status.OPEN,
    )
    is_test = models.BooleanField("тестовая запись", default=False)

    class Meta:
        ordering = ["status", "due_at", "-id"]
        verbose_name = "задача"
        verbose_name_plural = "задачи"

    def __str__(self):
        return self.title


class Funnel(TimeStamped):
    name = models.CharField("название", max_length=200)
    source = models.OneToOneField(
        AppealSource,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="funnel",
        verbose_name="сайт",
    )
    is_default = models.BooleanField("общая воронка", default=False)
    is_test = models.BooleanField("тестовая запись", default=False)

    class Meta:
        ordering = ["name"]
        verbose_name = "воронка"
        verbose_name_plural = "воронки"
        constraints = [
            models.UniqueConstraint(
                fields=["is_default"],
                condition=models.Q(is_default=True),
                name="one_default_funnel",
            )
        ]

    def __str__(self):
        return self.name


class Deal(TimeStamped):
    class Stage(models.TextChoices):
        NEW = "new", "Новая"
        CONTACT_MADE = "contact_made", "Контакт установлен"
        HANDED = "handed_to_agent", "Передано агенту"
        IN_PROGRESS = "in_progress", "В работе"
        PAYMENT = "payment", "Оплата"
        CLOSED = "closed", "Закрыта"

    class Outcome(models.TextChoices):
        SUCCESS = "success", "Успех"
        FAILURE = "failure", "Провал"

    number = models.CharField("номер", max_length=32, unique=True)
    funnel = models.ForeignKey(Funnel, on_delete=models.PROTECT, related_name="deals", verbose_name="воронка")
    title = models.CharField("название", max_length=300, blank=True)
    contact = models.ForeignKey(
        Contact,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="deals",
        verbose_name="клиент",
    )
    company = models.ForeignKey(
        Company,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="deals",
        verbose_name="компания",
    )
    source = models.ForeignKey(
        AppealSource,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="deals",
        verbose_name="источник",
    )
    appeal = models.OneToOneField(
        Appeal,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="deal",
        verbose_name="обращение",
    )
    agent = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="agent_deals",
        verbose_name="агент",
    )
    stage = models.CharField("этап", max_length=32, choices=Stage.choices, default=Stage.NEW)
    outcome = models.CharField("исход", max_length=16, choices=Outcome.choices, blank=True)
    is_test = models.BooleanField("тестовая запись", default=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="deals_created",
    )

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "сделка"
        verbose_name_plural = "сделки"

    def __str__(self):
        return self.number


class Call(TimeStamped):
    class Direction(models.TextChoices):
        INCOMING = "incoming", "Входящий"
        OUTGOING = "outgoing", "Исходящий"
        MISSED = "missed", "Пропущенный"

    direction = models.CharField("направление", max_length=16, choices=Direction.choices)
    phone = models.CharField("телефон", max_length=64)
    phone_normalized = models.CharField(max_length=32, blank=True, db_index=True)
    person_name = models.CharField("имя", max_length=300, blank=True)
    started_at = models.DateTimeField("когда")
    duration_seconds = models.PositiveIntegerField("длительность, секунды", null=True, blank=True)
    source = models.ForeignKey(
        AppealSource,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="calls",
        verbose_name="источник",
    )
    contact = models.ForeignKey(
        Contact,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="calls",
        verbose_name="клиент",
    )
    appeal = models.ForeignKey(
        Appeal,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="calls",
        verbose_name="обращение",
    )
    recording = models.FileField("запись разговора", upload_to="calls/%Y/%m/", blank=True)
    note = models.TextField("заметка", blank=True)
    is_test = models.BooleanField("тестовая запись", default=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="calls_logged",
    )

    class Meta:
        ordering = ["-started_at", "-id"]
        verbose_name = "звонок"
        verbose_name_plural = "звонки"

    def save(self, *args, **kwargs):
        self.phone_normalized = normalize_phone(self.phone)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.get_direction_display()} {self.phone}"


class ClientMessage(TimeStamped):
    class Direction(models.TextChoices):
        IN = "in", "От клиента"
        OUT = "out", "От службы"

    appeal = models.ForeignKey(Appeal, on_delete=models.CASCADE, related_name="client_messages")
    direction = models.CharField("направление", max_length=8, choices=Direction.choices)
    body = models.TextField("текст")
    external_id = models.CharField("номер в мессенджере", max_length=128, unique=True, null=True, blank=True)
    delivered = models.BooleanField("доставлено клиенту", default=True)
    delivery_note = models.CharField("заметка о доставке", max_length=300, blank=True)
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="client_messages",
    )

    class Meta:
        ordering = ["id"]
        verbose_name = "сообщение клиента"
        verbose_name_plural = "сообщения клиентов"

    def __str__(self):
        return f"{self.appeal_id}:{self.direction}"


class HistoryEntry(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="history_entries",
    )
    appeal = models.ForeignKey(
        Appeal,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="history",
    )
    order = models.ForeignKey(
        Order,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="history",
    )
    entity_type = models.CharField(max_length=64)
    entity_id = models.CharField(max_length=64)
    field = models.CharField(max_length=64)
    field_label = models.CharField(max_length=120)
    old_value = models.TextField(blank=True)
    new_value = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name = "запись истории"
        verbose_name_plural = "история изменений"

    def __str__(self):
        return f"{self.field_label}:{self.entity_id}"


class OrderChangeRequest(TimeStamped):
    class State(models.TextChoices):
        PENDING = "pending", "Ждёт директора"
        READ = "read", "Директор прочитал"

    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name="change_requests",
        verbose_name="заказ",
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        on_delete=models.SET_NULL,
        related_name="order_change_requests",
        verbose_name="автор",
    )
    text = models.TextField("что поправить")
    state = models.CharField(
        "состояние",
        max_length=16,
        choices=State.choices,
        default=State.PENDING,
    )
    read_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="read_order_change_requests",
        verbose_name="прочитал",
    )
    read_at = models.DateTimeField("прочитан", null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name = "запрос на правку"
        verbose_name_plural = "запросы на правку"

    def __str__(self):
        return f"{self.order_id}: {self.text[:40]}"


class IdempotencyRecord(models.Model):
    key = models.CharField(max_length=128)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="idempotency_records",
    )
    path = models.CharField(max_length=255)
    status_code = models.PositiveIntegerField(default=0)
    response_body = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("user", "key")]


class AutomationSetting(models.Model):
    code = models.CharField(max_length=64, unique=True)
    title = models.CharField(max_length=200)
    hours = models.PositiveIntegerField(null=True, blank=True)
    minutes = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        verbose_name = "настройка срока"
        verbose_name_plural = "настройки сроков"

    def __str__(self):
        return self.title


class NumberSequence(models.Model):
    code = models.CharField(max_length=32, primary_key=True)
    last_value = models.PositiveIntegerField(default=0)
