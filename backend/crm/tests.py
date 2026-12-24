from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import RequestFactory, SimpleTestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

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
    Document,
    Funnel,
    HistoryEntry,
    Order,
    StaffRole,
    StaffTask,
    Vehicle,
)

User = get_user_model()


class CrmApiTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create(username="tester", first_name="Проверка", last_name="ТЕСТ")
        self.user.set_unusable_password()
        self.user.save()
        StaffRole.objects.create(user=self.user, role=StaffRole.Code.ADMIN_LOGISTICIAN)
        self.client.force_authenticate(self.user)
        self.dispatcher = User.objects.create(username="desk", first_name="Диспетчер", last_name="ТЕСТ")
        self.dispatcher.set_unusable_password()
        self.dispatcher.save()
        StaffRole.objects.create(user=self.dispatcher, role=StaffRole.Code.DISPATCHER)
        self.desk = APIClient()
        self.desk.force_authenticate(self.dispatcher)
        self.order_n = 0

    def make_order(self, **kwargs):
        self.order_n += 1
        defaults = {"number": f"ЗАК-Т{self.order_n:04d}", "stage": Order.Stage.IN_WORK, "is_test": True}
        defaults.update(kwargs)
        return Order.objects.create(**defaults)

    def test_anonymous_cannot_read_appeals(self):
        response = APIClient().get("/api/appeals/")
        self.assertEqual(response.status_code, 401)

    def test_same_phone_does_not_merge_records(self):
        Contact.objects.create(full_name="ТЕСТ Старый", phone="8 (000) 111-22-33", is_test=True)
        first = self.desk.post(
            "/api/appeals/",
            {"phone": "+7 000 111-22-33", "summary": "ТЕСТ. Первый звонок", "is_test": True},
            format="json",
        )
        self.assertEqual(first.status_code, 201, first.data)
        self.assertEqual(len(first.data["possible_matches"]["contacts"]), 1)
        self.assertEqual(Contact.objects.count(), 1)
        second = self.desk.post(
            "/api/appeals/",
            {"phone": "+7 000 111-22-33", "person_name": "ТЕСТ Новый", "summary": "ТЕСТ. Повтор", "is_test": True},
            format="json",
        )
        self.assertEqual(second.status_code, 201, second.data)
        self.assertEqual(Appeal.objects.count(), 2)
        self.assertEqual(second.data["possible_matches"]["appeals"][0]["id"], first.data["id"])

        created = self.desk.post(
            f"/api/appeals/{second.data['id']}/create-order/",
            {"contact_mode": "new"},
            format="json",
        )
        self.assertEqual(created.status_code, 201, created.data)
        self.assertEqual(Contact.objects.count(), 2)
        appeal = Appeal.objects.get(pk=second.data["id"])
        self.assertEqual(appeal.status, Appeal.Status.ORDER_CREATED)
        self.assertNotEqual(
            created.data["contacts"][0]["contact"]["full_name"],
            "ТЕСТ Старый",
        )

    def test_idempotent_create_does_not_duplicate(self):
        payload = {"summary": "ТЕСТ. Повторная отправка", "is_test": True}
        rejected = self.desk.post(
            "/api/appeals/",
            {"person_name": "ТЕСТ"},
            format="json",
            HTTP_IDEMPOTENCY_KEY="same-form",
        )
        self.assertEqual(rejected.status_code, 400)
        first = self.desk.post(
            "/api/appeals/",
            payload,
            format="json",
            HTTP_IDEMPOTENCY_KEY="same-form",
        )
        second = self.desk.post(
            "/api/appeals/",
            payload,
            format="json",
            HTTP_IDEMPOTENCY_KEY="same-form",
        )
        self.assertEqual(first.status_code, 201, first.data)
        self.assertEqual(second.status_code, 201, second.data)
        self.assertEqual(first.data["id"], second.data["id"])
        self.assertEqual(Appeal.objects.count(), 1)
        tasks = StaffTask.objects.filter(appeal_id=first.data["id"])
        self.assertEqual(tasks.count(), 2)
        self.assertTrue(tasks.filter(kind=StaffTask.Kind.PROCESS, due_at__isnull=True).exists())
        callback = tasks.get(kind=StaffTask.Kind.CALLBACK)
        self.assertIsNotNone(callback.due_at)
        self.assertEqual(Deal.objects.filter(appeal_id=first.data["id"]).count(), 1)

    def test_processing_due_uses_only_configured_hours(self):
        AutomationSetting.objects.update_or_create(
            code="appeal_processing_hours",
            defaults={"title": "Срок задачи на обработку нового обращения, часы", "hours": 5},
        )
        response = self.desk.post(
            "/api/appeals/",
            {"summary": "ТЕСТ. Со сроком", "is_test": True},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        task = StaffTask.objects.get(appeal_id=response.data["id"], kind=StaffTask.Kind.PROCESS)
        self.assertIsNotNone(task.due_at)
        callback = StaffTask.objects.get(appeal_id=response.data["id"], kind=StaffTask.Kind.CALLBACK)
        remaining = callback.due_at - timezone.now()
        self.assertGreater(remaining, timedelta(minutes=8))
        self.assertLess(remaining, timedelta(minutes=12))

    def test_refusal_requires_reason_and_delete_is_disabled(self):
        created = self.desk.post(
            "/api/appeals/",
            {"summary": "ТЕСТ. Отказ", "is_test": True},
            format="json",
        )
        appeal_id = created.data["id"]
        rejected = self.desk.patch(
            f"/api/appeals/{appeal_id}/",
            {"status": "refused"},
            format="json",
        )
        self.assertEqual(rejected.status_code, 400)
        saved = self.desk.patch(
            f"/api/appeals/{appeal_id}/",
            {"status": "refused", "reason": "ТЕСТ. Причина отказа"},
            format="json",
        )
        self.assertEqual(saved.status_code, 200, saved.data)
        removed = self.desk.delete(f"/api/appeals/{appeal_id}/")
        self.assertEqual(removed.status_code, 403)
        self.assertTrue(Appeal.objects.filter(pk=appeal_id).exists())

    def test_line_amount_and_cost_history(self):
        order = self.make_order()
        line = self.client.post(
            f"/api/orders/{order.id}/lines/",
            {"name": "ТЕСТ. Позиция", "quantity": "2", "price": "150.50", "unit": "шт."},
            format="json",
        )
        self.assertEqual(line.status_code, 201, line.data)
        self.assertEqual(line.data["amount"], "301.00")
        first = self.client.patch(
            f"/api/orders/{order.id}/",
            {"agreed_cost": "1500.00"},
            format="json",
        )
        second = self.client.patch(
            f"/api/orders/{order.id}/",
            {"agreed_cost": "1800.00"},
            format="json",
        )
        self.assertEqual(first.status_code, 200, first.data)
        self.assertEqual(second.status_code, 200, second.data)
        entry = HistoryEntry.objects.filter(order=order, field="agreed_cost").order_by("-id").first()
        self.assertIsNotNone(entry)
        self.assertEqual(entry.old_value, "1500.00")
        self.assertEqual(entry.new_value, "1800.00")
        price = self.client.patch(
            f"/api/orders/{order.id}/lines/{line.data['id']}/",
            {"price": "160.00"},
            format="json",
        )
        self.assertEqual(price.status_code, 200, price.data)
        self.assertEqual(price.data["amount"], "320.00")
        self.assertTrue(HistoryEntry.objects.filter(order=order, field="price").exists())

    def test_payment_updates_balance_without_changing_stage(self):
        agent_user = User.objects.create(username="payer", first_name="Агент", last_name="ТЕСТ")
        agent_user.set_unusable_password()
        agent_user.save()
        StaffRole.objects.create(user=agent_user, role=StaffRole.Code.AGENT)
        payer = APIClient()
        payer.force_authenticate(agent_user)
        order = self.make_order(
            stage=Order.Stage.HANDED_TO_CONTRACTORS,
            settlement_status=Order.Settlement.OPEN,
            agent=agent_user,
        )
        line = self.client.post(
            f"/api/orders/{order.id}/lines/",
            {"name": "ТЕСТ. Позиция", "quantity": "1", "price": "500.00"},
            format="json",
        )
        self.assertEqual(line.status_code, 201, line.data)
        cashless = payer.post(
            f"/api/orders/{order.id}/payments/",
            {
                "amount": "500.00",
                "paid_on": "2026-11-01",
                "method": "terminal",
            },
            format="json",
        )
        self.assertEqual(cashless.status_code, 201, cashless.data)
        self.assertTrue(cashless.data["awaiting_provider"])
        self.assertFalse(cashless.data["affects_balance"])
        order.refresh_from_db()
        self.assertEqual(order.stage, Order.Stage.HANDED_TO_CONTRACTORS)
        self.assertEqual(order.settlement_status, Order.Settlement.OPEN)
        office = User.objects.create(username="office-payer", first_name="Касса", last_name="ТЕСТ")
        office.set_unusable_password()
        office.save()
        StaffRole.objects.create(user=office, role=StaffRole.Code.SUPERADMIN)
        office_client = APIClient()
        office_client.force_authenticate(office)
        missing_receipt = office_client.post(
            f"/api/orders/{order.id}/payments/",
            {"amount": "200.00", "paid_on": "2026-11-01", "method": "cash"},
            format="json",
        )
        self.assertEqual(missing_receipt.status_code, 400)
        agent_cash = payer.post(
            f"/api/orders/{order.id}/payments/",
            {"amount": "0.00", "paid_on": "2026-11-01", "method": "cash"},
            format="json",
        )
        self.assertEqual(agent_cash.status_code, 400)
        partial = payer.post(
            f"/api/orders/{order.id}/payments/",
            {
                "amount": "200.00",
                "paid_on": "2026-11-01",
                "method": "cash",
                "confirmation_file": SimpleUploadedFile("receipt.txt", b"receipt"),
            },
        )
        self.assertEqual(partial.status_code, 201, partial.data)
        order.refresh_from_db()
        self.assertEqual(order.stage, Order.Stage.HANDED_TO_CONTRACTORS)
        self.assertEqual(order.settlement_status, Order.Settlement.PARTIAL)
        rest = payer.post(
            f"/api/orders/{order.id}/payments/",
            {
                "amount": "300.00",
                "paid_on": "2026-11-01",
                "method": "cash",
                "confirmation_file": SimpleUploadedFile("receipt-2.txt", b"receipt"),
            },
        )
        self.assertEqual(rest.status_code, 201, rest.data)
        order.refresh_from_db()
        self.assertEqual(order.settlement_status, Order.Settlement.SETTLED)
        self.assertEqual(order.stage, Order.Stage.HANDED_TO_CONTRACTORS)
        locked = self.client.patch(
            f"/api/orders/{order.id}/",
            {"settlement_status": "open"},
            format="json",
        )
        self.assertEqual(locked.status_code, 403)
        self.client.patch(f"/api/orders/{order.id}/", {"stage": "supplied"}, format="json")
        order.refresh_from_db()
        self.assertEqual(order.stage, Order.Stage.SUPPLIED)
        self.assertEqual(order.settlement_status, Order.Settlement.SETTLED)
        provider = APIClient().post("/api/payments/provider/", {"payment_id": cashless.data["id"]}, format="json")
        self.assertEqual(provider.status_code, 404)

    def test_vehicle_and_crew_overlaps_are_reported(self):
        vehicle = Vehicle.objects.create(name="ТЕСТ. Автомобиль", is_test=True)
        crew = Crew.objects.create(name="ТЕСТ. Бригада", is_test=True)
        order = self.make_order()
        other = self.make_order()
        base = {
            "work_type": "ТЕСТ. Выезд",
            "vehicle_id": vehicle.id,
            "crew_id": crew.id,
            "planned_start": "2026-11-02T07:00:00Z",
            "planned_end": "2026-11-02T09:00:00Z",
        }
        first = self.client.post(f"/api/orders/{order.id}/assignments/", base, format="json")
        self.assertEqual(first.status_code, 201, first.data)
        overlap = {
            "work_type": "ТЕСТ. Второй выезд",
            "vehicle_id": vehicle.id,
            "planned_start": "2026-11-02T08:00:00Z",
            "planned_end": "2026-11-02T10:00:00Z",
        }
        blocked = self.client.post(f"/api/orders/{other.id}/assignments/", overlap, format="json")
        self.assertEqual(blocked.status_code, 409)
        self.assertEqual(blocked.data["conflicts"][0]["resource"], "vehicle")
        self.assertEqual(Assignment.objects.count(), 1)
        overlap["acknowledge_overlap"] = True
        saved = self.client.post(f"/api/orders/{other.id}/assignments/", overlap, format="json")
        self.assertEqual(saved.status_code, 201, saved.data)
        self.assertTrue(saved.data["overlap_acknowledged"])
        self.assertTrue(saved.data["conflicts"])
        crew_overlap = {
            "work_type": "ТЕСТ. Бригада повторно",
            "crew_id": crew.id,
            "planned_start": "2026-11-02T08:30:00Z",
            "planned_end": "2026-11-02T09:30:00Z",
        }
        blocked_crew = self.client.post(
            f"/api/orders/{other.id}/assignments/",
            crew_overlap,
            format="json",
        )
        self.assertEqual(blocked_crew.status_code, 409)
        self.assertEqual(blocked_crew.data["conflicts"][0]["resource"], "crew")

    def test_document_file_requires_auth(self):
        order = self.make_order()
        document = Document.objects.create(
            order=order,
            doc_type="ТЕСТ. Файл",
            is_test=True,
            file=SimpleUploadedFile("note.txt", b"test-file"),
        )
        url = f"/api/documents/{document.id}/file/"
        self.assertEqual(APIClient().get(url).status_code, 401)
        opened = self.client.get(url)
        self.assertEqual(opened.status_code, 200)
        self.assertIn(b"test-file", b"".join(opened.streaming_content))

    def test_admin_cannot_annul_or_delete_order(self):
        order = self.make_order()
        rejected = self.client.patch(
            f"/api/orders/{order.id}/",
            {"stage": "cancelled", "cancel_reason": "ТЕСТ. Отмена"},
            format="json",
        )
        self.assertEqual(rejected.status_code, 403, rejected.data)
        self.assertEqual(self.client.delete(f"/api/orders/{order.id}/").status_code, 403)

    def test_login_accepts_capitalized_username(self):
        user = User.objects.create(username="agent")
        user.set_password("secret-pass")
        user.save()
        response = APIClient().post(
            "/api/auth/login/",
            {"username": "Agent", "password": "secret-pass"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["user"]["username"], "agent")
        self.assertIn("no-store", response["Cache-Control"])

    def test_compact_login_requires_password_and_issues_a_working_token(self):
        self.user.set_password("example-test-only")
        self.user.save()
        url = "/api/auth/login/?format=json&check=123&token_only=1"
        client = APIClient()
        bad = client.post(url, {"username": self.user.username, "password": "wrong"}, format="json")
        self.assertEqual(bad.status_code, 400)
        self.assertNotIn("token", bad.data)
        self.assertIn("no-store", bad["Cache-Control"])

        for encoding in ("json", "multipart"):
            with self.subTest(encoding=encoding):
                result = client.post(
                    url,
                    {"username": self.user.username, "password": "example-test-only"},
                    format=encoding,
                )
                self.assertEqual(result.status_code, 200)
                self.assertEqual(set(result.data), {"token"})
                self.assertIn("no-store", result["Cache-Control"])
                self.assertIn("private", result["Cache-Control"])
                me = client.get("/api/me/", HTTP_AUTHORIZATION="Token " + result.data["token"])
                self.assertEqual(me.status_code, 200)
                self.assertEqual(me.data["id"], self.user.id)
                self.assertIn(StaffRole.Code.ADMIN_LOGISTICIAN, me.data["roles"])

    @override_settings(DEMO_LOGIN=False)
    def test_demo_login_hidden_when_disabled(self):
        response = APIClient().post("/api/auth/demo-login/")
        self.assertEqual(response.status_code, 404)

    @override_settings(DEMO_LOGIN=True)
    def test_demo_login_when_enabled(self):
        User.objects.create(username="demo", first_name="Сотрудник", last_name="ТЕСТ")
        response = APIClient().post("/api/auth/demo-login/")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data["user"]["permissions_enforced"])
        self.assertIn("token", response.data)


class RoleAccessTests(APITestCase):
    def setUp(self):
        self.director = self.person("director-user", StaffRole.Code.DIRECTOR)
        self.dispatcher = self.person("dispatcher-user", StaffRole.Code.DISPATCHER)
        self.admin = self.person("admin-user", StaffRole.Code.ADMIN_LOGISTICIAN)
        self.agent = self.person("agent-user", StaffRole.Code.AGENT)
        self.other = self.person("other-agent", StaffRole.Code.AGENT)
        Contractor.objects.get_or_create(code="favorit", defaults={"name": "ТЕСТ Фаворит", "is_test": True})
        Contractor.objects.get_or_create(
            code="transport_1",
            defaults={"name": "ТЕСТ Транспортная компания 1", "is_test": True},
        )
        self.own = Order.objects.create(
            number="ЗАК-РОЛЬ-1",
            agent=self.agent,
            stage=Order.Stage.IN_WORK,
            is_test=True,
            agreed_cost="100.00",
        )
        self.foreign = Order.objects.create(
            number="ЗАК-РОЛЬ-2",
            agent=self.other,
            stage=Order.Stage.IN_WORK,
            is_test=True,
            agreed_cost="900.00",
        )

    def test_superadmin_has_all_crm_capabilities(self):
        from .access import ALL_CAPS, capabilities_for, has_director_access, order_access

        user = self.person("superadmin-user", StaffRole.Code.SUPERADMIN)
        self.assertEqual(capabilities_for(user), ALL_CAPS)
        self.assertTrue(has_director_access(user))
        permissions = order_access(user, self.foreign)
        for action in ("edit_stage", "record_payment", "confirm_payment", "annul_order", "delete_order"):
            self.assertTrue(permissions[action], action)
        self.assertEqual(self.as_user(user).get("/api/staff/").status_code, 200)

    def test_only_superadmin_can_assign_role_or_edit_superadmin(self):
        user = self.person("superadmin-user", StaffRole.Code.SUPERADMIN)
        target_url = f"/api/staff/{user.pk}/"
        agent_url = f"/api/staff/{self.agent.pk}/"
        regular_admin = self.as_user(self.admin)
        roles = [StaffRole.Code.SUPERADMIN]

        response = regular_admin.post(
            "/api/staff/", {"username": "denied-superadmin", "roles": roles}, format="json"
        )
        self.assertEqual(response.status_code, 403)
        self.assertFalse(User.objects.filter(username="denied-superadmin").exists())
        response = regular_admin.patch(agent_url, {"roles": roles, "first_name": "Denied"}, format="json")
        self.assertEqual(response.status_code, 403)
        self.agent.refresh_from_db()
        self.assertNotEqual(self.agent.first_name, "Denied")
        response = regular_admin.patch(target_url, {"password": "denied-test-password"}, format="json")
        self.assertEqual(response.status_code, 403)
        user.refresh_from_db()
        self.assertFalse(user.has_usable_password())

        response = self.as_user(user).patch(agent_url, {"roles": roles}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["roles"], roles)

    def test_crm_superadmin_cannot_reset_django_admin_password(self):
        user = self.person("superadmin-user", StaffRole.Code.SUPERADMIN)
        django_admin = User.objects.create_superuser("django-admin", password="old-test-password")
        response = self.as_user(user).patch(
            f"/api/staff/{django_admin.pk}/", {"password": "new-test-password"}, format="json"
        )
        self.assertEqual(response.status_code, 403)
        django_admin.refresh_from_db()
        self.assertTrue(django_admin.check_password("old-test-password"))

    def test_staff_card_shows_number_phone_and_open_orders(self):
        from .models import StaffProfile

        StaffProfile.objects.create(user=self.agent, phone="+7 000 200-00-11", personnel_number="А-14")
        self.own.logistician = self.admin
        self.own.save(update_fields=["logistician"])
        Order.objects.create(number="ЗАК-РОЛЬ-ГОТОВ", agent=self.agent, stage=Order.Stage.COMPLETED, is_test=True)
        listed = self.as_user(self.admin).get("/api/staff/")
        self.assertEqual(listed.status_code, 200, listed.data)
        agent_row = next(item for item in listed.data if item["id"] == self.agent.id)
        self.assertEqual(agent_row["personnel_number"], "А-14")
        self.assertEqual(agent_row["phone"], "+7 000 200-00-11")
        self.assertEqual(agent_row["orders_in_progress"], 1)
        admin_row = next(item for item in listed.data if item["id"] == self.admin.id)
        self.assertEqual(admin_row["orders_in_progress"], 1)
        saved = self.as_user(self.admin).patch(
            f"/api/staff/{self.agent.id}/",
            {"personnel_number": "А-15", "phone": "+7 000 200-00-19"},
            format="json",
        )
        self.assertEqual(saved.status_code, 200, saved.data)
        self.assertEqual(saved.data["personnel_number"], "А-15")
        self.assertEqual(saved.data["phone"], "+7 000 200-00-19")
        self.assertEqual(saved.data["orders_in_progress"], 1)

    def test_contact_order_card_shows_trip_facts(self):
        from .models import Deceased, OrderContact, Place

        morgue = Place.objects.create(name="ТЕСТ Морг карточки", is_morgue=True, is_test=True)
        cemetery = Place.objects.create(name="ТЕСТ Кладбище карточки", is_cemetery=True, is_test=True)
        deceased = Deceased.objects.create(full_name="ТЕСТ Усопший карточки", is_test=True)
        contact = Contact.objects.create(full_name="ТЕСТ Заказчик карточки", phone="+7 000 640-00-77", is_test=True)
        self.own.deceased = deceased
        self.own.client_address = "ТЕСТ улица 7"
        self.own.morgue = morgue
        self.own.burial_place = cemetery
        self.own.belongings_delivery_at = timezone.now()
        self.own.farewell_departure_at = timezone.now() + timedelta(days=1)
        self.own.phone_withheld = True
        self.own.save()
        OrderContact.objects.create(order=self.own, contact=contact, role=OrderContact.Role.CUSTOMER)
        card = self.as_user(self.dispatcher).get(f"/api/contacts/{contact.id}/")
        self.assertEqual(card.status_code, 200, card.data)
        row = next(item for item in card.data["linked_orders"] if item["id"] == self.own.id)
        self.assertEqual(row["deceased_name"], "ТЕСТ Усопший карточки")
        self.assertEqual(row["customer_name"], "ТЕСТ Заказчик карточки")
        self.assertIn("640-00-77", row["customer_phone"])
        self.assertFalse(row["phone_hidden"])
        self.assertEqual(row["client_address"], "ТЕСТ улица 7")
        self.assertEqual(row["morgue_name"], "ТЕСТ Морг карточки")
        self.assertEqual(row["burial_place_name"], "ТЕСТ Кладбище карточки")
        self.assertTrue(row["delivery_at"])
        self.assertTrue(row["burial_at"])
        hidden = self.as_user(self.agent).get(f"/api/contacts/{contact.id}/")
        self.assertEqual(hidden.status_code, 200, hidden.data)
        agent_row = next(item for item in hidden.data["linked_orders"] if item["id"] == self.own.id)
        self.assertEqual(agent_row["customer_phone"], "")
        self.assertTrue(agent_row["phone_hidden"])

    def test_director_order_list_shows_trip_facts(self):
        from .models import Deceased, OrderContact, Place

        morgue = Place.objects.create(name="ТЕСТ Морг списка", is_morgue=True, is_test=True)
        cemetery = Place.objects.create(name="ТЕСТ Кладбище списка", is_cemetery=True, is_test=True)
        deceased = Deceased.objects.create(full_name="ТЕСТ Усопший списка", is_test=True)
        contact = Contact.objects.create(full_name="ТЕСТ Заказчик списка", phone="+7 000 640-00-88", is_test=True)
        self.own.deceased = deceased
        self.own.client_address = "ТЕСТ улица списка"
        self.own.morgue = morgue
        self.own.burial_place = cemetery
        self.own.belongings_delivery_at = timezone.now()
        self.own.farewell_departure_at = timezone.now() + timedelta(days=1)
        self.own.phone_withheld = True
        self.own.save()
        OrderContact.objects.create(order=self.own, contact=contact, role=OrderContact.Role.CUSTOMER)
        listed = self.as_user(self.director).get("/api/orders/")
        self.assertEqual(listed.status_code, 200, listed.data)
        row = next(item for item in listed.data["results"] if item["id"] == self.own.id)
        self.assertEqual(row["deceased_name"], "ТЕСТ Усопший списка")
        self.assertIn("640-00-88", row["customer_phone"])
        self.assertFalse(row["phone_hidden"])
        self.assertEqual(row["client_address"], "ТЕСТ улица списка")
        self.assertEqual(row["morgue"]["name"], "ТЕСТ Морг списка")
        self.assertEqual(row["burial_place"]["name"], "ТЕСТ Кладбище списка")
        self.assertTrue(row["belongings_delivery_at"])
        self.assertTrue(row["farewell_departure_at"])
        hidden = self.as_user(self.agent).get("/api/orders/")
        self.assertEqual(hidden.status_code, 200, hidden.data)
        agent_row = next(item for item in hidden.data["results"] if item["id"] == self.own.id)
        self.assertEqual(agent_row["customer_phone"], "")
        self.assertTrue(agent_row["phone_hidden"])

    def test_director_deceased_tab_returns_full_deceased_facts(self):
        from datetime import date

        from .models import Deceased, Place

        cemetery = Place.objects.create(
            name="ТЕСТ Кладбище усопшего",
            address="ТЕСТ адрес кладбища",
            is_cemetery=True,
            is_test=True,
        )
        deceased = Deceased.objects.create(
            full_name="ТЕСТ Усопший Пётр Петрович",
            birth_date=date(1940, 1, 2),
            death_date=date(2026, 11, 1),
            death_place="ТЕСТ квартира",
            is_test=True,
        )
        self.own.deceased = deceased
        self.own.burial_place = cemetery
        self.own.checked_out = True
        self.own.save(update_fields=["deceased", "burial_place", "checked_out"])
        detail = self.as_user(self.director).get(f"/api/orders/{self.own.id}/")
        self.assertEqual(detail.status_code, 200, detail.data)
        self.assertEqual(detail.data["deceased"]["full_name"], "ТЕСТ Усопший Пётр Петрович")
        self.assertEqual(detail.data["deceased"]["birth_date"], "1940-01-02")
        self.assertEqual(detail.data["deceased"]["death_date"], "2026-11-01")
        self.assertEqual(detail.data["deceased"]["death_place"], "ТЕСТ квартира")
        self.assertEqual(detail.data["burial_place"]["name"], "ТЕСТ Кладбище усопшего")
        self.assertEqual(detail.data["burial_place"]["address"], "ТЕСТ адрес кладбища")
        logistician = self.as_user(self.admin).get(f"/api/orders/{self.own.id}/")
        self.assertEqual(logistician.status_code, 200, logistician.data)
        self.assertEqual(logistician.data["deceased"]["full_name"], "ТЕСТ Усопший Пётр Петрович")
        self.assertEqual(logistician.data["deceased"]["birth_date"], "1940-01-02")
        self.assertEqual(logistician.data["deceased"]["death_date"], "2026-11-01")
        self.assertEqual(logistician.data["deceased"]["death_place"], "ТЕСТ квартира")
        self.assertEqual(logistician.data["burial_place"]["name"], "ТЕСТ Кладбище усопшего")
        self.assertEqual(self.as_user(self.agent).get(f"/api/orders/{self.foreign.id}/").status_code, 404)
        self.assertEqual(
            self.as_user(self.agent).patch(
                f"/api/orders/{self.own.id}/",
                {"death_place": "ТЕСТ чужое место"},
                format="json",
            ).status_code,
            403,
        )
        self.assertEqual(
            self.as_user(self.admin).patch(
                f"/api/orders/{self.own.id}/",
                {"death_place": "ТЕСТ место логиста"},
                format="json",
            ).status_code,
            403,
        )
        opened = self.as_user(self.director).post(f"/api/orders/{self.own.id}/editing/", {"open": True}, format="json")
        self.assertEqual(opened.status_code, 200, opened.data)
        saved = self.as_user(self.director).patch(
            f"/api/orders/{self.own.id}/",
            {"death_place": "ТЕСТ больница"},
            format="json",
        )
        self.assertEqual(saved.status_code, 200, saved.data)
        self.assertEqual(saved.data["deceased"]["death_place"], "ТЕСТ больница")
        deceased.refresh_from_db()
        self.assertEqual(deceased.death_place, "ТЕСТ больница")

    def test_logistician_board_splits_contractor_tasks_and_open_counts(self):
        from .models import Assignment, Contractor, Notification

        favorit = Contractor.objects.get(code="favorit")
        transport = Contractor.objects.get(code="transport_1")
        self.own.stage = Order.Stage.PAID
        self.own.settlement_status = Order.Settlement.SETTLED
        self.own.save(update_fields=["stage", "settlement_status"])
        Assignment.objects.create(
            order=self.own,
            kind=Assignment.Kind.GOODS,
            contractor=favorit,
            work_type="ТЕСТ Товары",
            status=Assignment.Status.PLANNED,
        )
        self.foreign.stage = Order.Stage.HANDED_TO_CONTRACTORS
        self.foreign.settlement_status = Order.Settlement.OPEN
        self.foreign.transport_marked_at = timezone.now()
        self.foreign.save(update_fields=["stage", "settlement_status", "transport_marked_at"])
        Assignment.objects.create(
            order=self.foreign,
            kind=Assignment.Kind.TRANSPORT,
            contractor=transport,
            work_type="ТЕСТ Транспорт",
            status=Assignment.Status.TRANSPORT_ASSIGNED,
        )
        Order.objects.create(
            number="ЗАК-РОЛЬ-ГОТОВ",
            stage=Order.Stage.COMPLETED,
            settlement_status=Order.Settlement.SETTLED,
            is_test=True,
        )
        Order.objects.create(
            number="ЗАК-РОЛЬ-ОТМЕНА",
            stage=Order.Stage.CANCELLED,
            settlement_status=Order.Settlement.OPEN,
            is_test=True,
        )
        board = self.as_user(self.admin).get("/api/dashboard/")
        self.assertEqual(board.status_code, 200, board.data)
        plaques = {row["value"]: row for row in board.data["orders_by_stage"]}
        self.assertEqual(plaques["in_work"]["label"], "В работе")
        self.assertEqual(plaques["in_work"]["count"], 2)
        self.assertEqual(plaques["unpaid"]["label"], "Не оплачен")
        self.assertEqual(plaques["unpaid"]["count"], 1)
        self.assertNotIn("paid", plaques)
        self.assertNotIn("handed_to_contractors", plaques)
        self.assertEqual(plaques["handed_goods"]["label"], "Передан подрядчику")
        self.assertEqual(plaques["handed_goods"]["count"], 1)
        self.assertEqual(plaques["transport_assigned"]["label"], "Назначен транспорт")
        self.assertEqual(plaques["transport_assigned"]["count"], 1)
        opened = self.as_user(self.admin).get("/api/orders/?open=1")
        self.assertEqual({row["id"] for row in opened.data["results"]}, {self.own.id, self.foreign.id})
        unpaid = self.as_user(self.admin).get("/api/orders/?unpaid=1")
        self.assertEqual({row["id"] for row in unpaid.data["results"]}, {self.foreign.id})
        handed = self.as_user(self.admin).get("/api/orders/?handed=1")
        self.assertEqual({row["id"] for row in handed.data["results"]}, {self.own.id})
        assigned = self.as_user(self.admin).get("/api/orders/?transport=1")
        self.assertEqual({row["id"] for row in assigned.data["results"]}, {self.foreign.id})
        director_board = self.as_user(self.director).get("/api/dashboard/")
        director_plaques = {row["value"]: row for row in director_board.data["orders_by_stage"]}
        self.assertIn("handed_to_contractors", director_plaques)
        self.assertNotIn("handed_goods", director_plaques)

        first = Notification.objects.create(user=self.admin, order=self.own, text="ТЕСТ. Первое уведомление")
        second = Notification.objects.create(user=self.admin, order=self.foreign, text="ТЕСТ. Второе уведомление")
        foreign_note = Notification.objects.create(user=self.agent, order=self.own, text="ТЕСТ. Чужое уведомление")
        listed = self.as_user(self.admin).get("/api/notifications/")
        self.assertEqual(listed.status_code, 200, listed.data)
        self.assertEqual(listed.data["unread"], 2)
        self.assertEqual({item["id"] for item in listed.data["items"]}, {first.id, second.id})
        denied = self.as_user(self.admin).post("/api/notifications/", {"id": foreign_note.id}, format="json")
        self.assertEqual(denied.status_code, 404)
        foreign_note.refresh_from_db()
        self.assertIsNone(foreign_note.read_at)
        marked = self.as_user(self.admin).post("/api/notifications/", {"id": first.id}, format="json")
        self.assertEqual(marked.status_code, 200, marked.data)
        first.refresh_from_db()
        self.assertIsNotNone(first.read_at)
        again = self.as_user(self.admin).get("/api/notifications/")
        self.assertEqual(again.data["unread"], 1)
        self.assertEqual([item["id"] for item in again.data["items"]], [second.id])
        self.assertEqual(Notification.objects.filter(pk=first.id).count(), 1)

    def test_kpi_order_links_filter_by_agent_and_keep_money_hidden(self):
        done = Order.objects.create(
            number="ЗАК-РОЛЬ-ГОТОВ-АГЕНТ",
            agent=self.agent,
            stage=Order.Stage.COMPLETED,
            is_test=True,
        )
        director = self.as_user(self.director)
        opened = director.get(f"/api/orders/?agent={self.agent.id}&open=1")
        self.assertEqual(opened.status_code, 200, opened.data)
        self.assertEqual({row["id"] for row in opened.data["results"]}, {self.own.id})
        completed = director.get(f"/api/orders/?agent={self.agent.id}&stage=completed")
        self.assertEqual({row["id"] for row in completed.data["results"]}, {done.id})
        self.assertIsNotNone(completed.data["results"][0]["lines_total"])
        bad = director.get("/api/orders/?agent=чужой")
        self.assertEqual(bad.status_code, 400)
        agent_view = self.as_user(self.agent).get(f"/api/orders/?agent={self.other.id}&open=1")
        self.assertEqual(agent_view.status_code, 200, agent_view.data)
        self.assertEqual(agent_view.data["results"], [])
        dispatcher_row = self.as_user(self.dispatcher).get(f"/api/orders/{self.own.id}/")
        self.assertIsNone(dispatcher_row.data["lines_total"])
        listed = self.as_user(self.dispatcher).get("/api/orders/?open=1")
        own_row = next(row for row in listed.data["results"] if row["id"] == self.own.id)
        self.assertIsNone(own_row["lines_total"])

    def test_director_hides_appeal_from_every_role(self):
        appeal = Appeal.objects.create(
            number="ОБР-СКРЫТЬ",
            summary="ТЕСТ. Скрыть обращение",
            status=Appeal.Status.IN_PROGRESS,
            agent=self.agent,
            is_test=True,
        )
        for user in (self.dispatcher, self.agent):
            denied = self.as_user(user).delete(f"/api/appeals/{appeal.id}/")
            self.assertEqual(denied.status_code, 403, user.username)
            self.assertTrue(Appeal.objects.filter(pk=appeal.id).exists())
        hidden_from_logistician = self.as_user(self.admin).delete(f"/api/appeals/{appeal.id}/")
        self.assertIn(hidden_from_logistician.status_code, (403, 404))
        self.assertTrue(Appeal.objects.filter(pk=appeal.id).exists())
        listed = self.as_user(self.director).get("/api/appeals/")
        row = next(item for item in listed.data["results"] if item["id"] == appeal.id)
        self.assertTrue(row["can_delete"])
        hidden = self.as_user(self.director).delete(f"/api/appeals/{appeal.id}/")
        self.assertEqual(hidden.status_code, 204)
        self.assertFalse(Appeal.objects.filter(pk=appeal.id).exists())
        stored = Appeal.all_objects.get(pk=appeal.id)
        self.assertIsNotNone(stored.deleted_at)
        self.assertEqual(stored.deleted_by_id, self.director.id)
        self.assertTrue(
            HistoryEntry.objects.filter(appeal_id=appeal.id, field="deleted_at", new_value=appeal.number).exists()
        )
        for user in (self.director, self.dispatcher, self.admin, self.agent):
            client = self.as_user(user)
            self.assertEqual(client.get(f"/api/appeals/{appeal.id}/").status_code, 404)
            numbers = {item["number"] for item in client.get("/api/appeals/").data["results"]}
            self.assertNotIn(appeal.number, numbers)

    def person(self, username, role):
        user = User.objects.create(username=username, last_name="ТЕСТ", first_name=username)
        user.set_unusable_password()
        user.save()
        StaffRole.objects.create(user=user, role=role)
        return user

    def as_user(self, user):
        client = APIClient()
        client.force_authenticate(user)
        return client

    def checkout_with_line(self, client, line):
        return client.post(
            "/api/orders/checkout/",
            {"customer_name": "ТЕСТ Цена", "lines": [line]},
            format="json",
        )

    def test_agent_sees_only_own_order_and_sends_change_request(self):
        client = self.as_user(self.agent)
        self.assertEqual(client.get(f"/api/orders/{self.foreign.id}/").status_code, 404)
        own = client.get(f"/api/orders/{self.own.id}/")
        self.assertEqual(own.status_code, 200, own.data)
        self.assertTrue(own.data["access"]["record_payment"])
        self.assertTrue(own.data["access"]["request_change"])
        self.assertFalse(own.data["access"]["confirm_payment"])
        self.assertFalse(own.data["access"]["close_order"])
        self.assertEqual(own.data["settlement_status"], Order.Settlement.OPEN)
        without_file = client.post(
            f"/api/orders/{self.own.id}/payments/",
            {"amount": "10.00", "paid_on": "2026-11-02", "method": "cash"},
            format="json",
        )
        self.assertEqual(without_file.status_code, 201, without_file.data)
        receipt = client.post(
            f"/api/orders/{self.own.id}/payments/",
            {
                "amount": "10.00",
                "paid_on": "2026-11-02",
                "method": "cash",
                "confirmation_file": SimpleUploadedFile("agent-receipt.txt", b"cash"),
            },
        )
        self.assertEqual(receipt.status_code, 201, receipt.data)
        self.assertEqual(
            client.patch(
                f"/api/orders/{self.own.id}/payments/{receipt.data['id']}/",
                {"amount": "11.00"},
                format="json",
            ).status_code,
            403,
        )
        self.own.comment = "ТЕСТ. От диспетчера"
        self.own.save(update_fields=["comment"])
        self.assertEqual(
            client.patch(f"/api/orders/{self.own.id}/", {"comment": "ТЕСТ. Агент переписал"}, format="json").status_code,
            403,
        )
        added = client.patch(f"/api/orders/{self.own.id}/", {"first_contact": "ТЕСТ. Домашний адрес"}, format="json")
        self.assertEqual(added.status_code, 200, added.data)
        self.assertEqual(added.data["first_contact"], "ТЕСТ. Домашний адрес")
        self.assertEqual(
            client.patch(f"/api/orders/{self.own.id}/", {"first_contact": "ТЕСТ. Другой адрес"}, format="json").status_code,
            403,
        )
        empty = client.post(f"/api/orders/{self.own.id}/change-request/", {"text": "  "}, format="json")
        self.assertEqual(empty.status_code, 400)
        asked = client.post(
            f"/api/orders/{self.own.id}/change-request/",
            {"text": "ТЕСТ. Поправить дату прощания"},
            format="json",
        )
        self.assertEqual(asked.status_code, 201, asked.data)
        self.assertEqual(asked.data["change_requests"][0]["state"], "pending")
        request_id = asked.data["change_requests"][0]["id"]
        self.assertEqual(
            self.as_user(self.admin)
            .post(f"/api/orders/{self.own.id}/change-request/{request_id}/read/", {}, format="json")
            .status_code,
            403,
        )
        director = self.as_user(self.director)
        board = director.get("/api/dashboard/")
        self.assertTrue(any(item["order_id"] == self.own.id for item in board.data["change_requests"]))
        read = director.post(f"/api/orders/{self.own.id}/change-request/{request_id}/read/", {}, format="json")
        self.assertEqual(read.status_code, 200, read.data)
        self.assertEqual(read.data["change_requests"][0]["state"], "read")
        closed = client.post(f"/api/orders/{self.own.id}/close/")
        self.assertEqual(closed.status_code, 403)

    def test_dispatcher_has_no_finances_and_assigns_agent(self):
        client = self.as_user(self.dispatcher)
        orders = client.get("/api/orders/")
        self.assertEqual(orders.status_code, 200, orders.data)
        self.assertGreaterEqual(orders.data["count"], 2)
        created = client.post(
            "/api/orders/",
            {
                "new_customer_name": "ТЕСТ Заказчик диспетчера",
                "new_customer_phone": "+7 000 500-00-01",
                "first_contact": "ТЕСТ. Первое общение",
                "is_test": True,
            },
            format="json",
        )
        self.assertEqual(created.status_code, 201, created.data)
        self.assertIsNotNone(created.data["accepted_at"])
        self.assertEqual(created.data["first_contact"], "ТЕСТ. Первое общение")
        self.assertFalse(created.data["access"]["annul_order"])
        self.assertFalse(created.data["access"]["delete_order"])
        self.assertTrue(created.data["access"]["request_cancellation"])
        blocked_stage = client.patch(
            f"/api/orders/{created.data['id']}/",
            {"stage": "cancelled", "cancel_reason": "ТЕСТ"},
            format="json",
        )
        self.assertEqual(blocked_stage.status_code, 403)
        self.assertEqual(client.delete(f"/api/orders/{created.data['id']}/").status_code, 403)
        empty = client.post(
            f"/api/orders/{self.foreign.id}/cancellation-request/",
            {"reason": "  "},
            format="json",
        )
        self.assertEqual(empty.status_code, 400)
        requested = client.post(
            f"/api/orders/{self.foreign.id}/cancellation-request/",
            {"reason": "ТЕСТ. Заказчик отказался"},
            format="json",
        )
        self.assertEqual(requested.status_code, 200, requested.data)
        self.assertEqual(requested.data["cancellation_state"], "pending")
        dashboard = client.get("/api/dashboard/")
        self.assertEqual(dashboard.status_code, 200, dashboard.data)
        self.assertIsNone(dashboard.data["totals"])
        self.assertEqual(client.get("/api/automation/").status_code, 403)
        calls = client.get("/api/calls/")
        self.assertEqual(calls.status_code, 200, calls.data)
        self.assertFalse(calls.data["telephony_connected"])
        self.assertEqual(calls.data["queue"], [])
        appeal = client.post(
            "/api/appeals/",
            {"summary": "ТЕСТ. Звонок диспетчера", "phone": "+7 000 200-00-01", "is_test": True},
            format="json",
        )
        self.assertEqual(appeal.status_code, 201, appeal.data)
        assigned = client.patch(
            f"/api/appeals/{appeal.data['id']}/",
            {"agent_id": self.agent.id},
            format="json",
        )
        self.assertEqual(assigned.status_code, 200, assigned.data)
        self.assertEqual(assigned.data["agent"]["id"], self.agent.id)
        made = client.post(f"/api/appeals/{appeal.data['id']}/create-order/", {}, format="json")
        self.assertEqual(made.status_code, 201, made.data)
        self.assertEqual(made.data["agent"]["id"], self.agent.id)
        self.assertEqual(made.data["accepted_by"]["id"], self.dispatcher.id)
        self.assertFalse(made.data["access"]["see_money"])

    def test_dispatcher_marks_ready_and_requests_a_change(self):
        from django.utils import timezone

        from .models import Assignment, Notification, OrderChangeRequest, OrderLine, Place, Vehicle

        vehicle = Vehicle.objects.create(name="ТЕСТ Катафалк", plate="ТЕСТ 001", is_test=True)
        place = Place.objects.create(name="ТЕСТ Кладбище", address="ТЕСТ адрес", is_test=True)
        dispatcher = self.as_user(self.dispatcher)
        card = dispatcher.get(f"/api/orders/{self.own.id}/")
        self.assertEqual(card.status_code, 200, card.data)
        self.assertTrue(card.data["access"]["edit_logistics"])
        self.assertTrue(card.data["access"]["mark_ready"])
        self.assertTrue(card.data["access"]["request_change"])
        self.assertFalse(card.data["access"]["see_money"])
        self.assertFalse(card.data["access"]["handoff"])
        self.assertEqual(dispatcher.get("/api/directories/vehicles/").status_code, 200)
        assigned = dispatcher.post(
            f"/api/orders/{self.own.id}/assignments/",
            {"work_type": "ТЕСТ Выезд", "vehicle_id": vehicle.id, "place_id": place.id},
            format="json",
        )
        self.assertEqual(assigned.status_code, 201, assigned.data)
        self.assertEqual(assigned.data["vehicle"]["id"], vehicle.id)
        from datetime import date

        from .models import Payment

        line = OrderLine.objects.create(order=self.own, name="ТЕСТ Венок", quantity="1", price="10.00")
        Payment.objects.create(order=self.own, amount="10.00", paid_on=date.today(), method="cash")
        delivered = dispatcher.patch(
            f"/api/orders/{self.own.id}/lines/{line.id}/",
            {"delivery": "delivery"},
            format="json",
        )
        self.assertEqual(delivered.status_code, 200, delivered.data)
        self.assertEqual(delivered.data["delivery"], "delivery")
        self.own.refresh_from_db()
        self.assertEqual(self.own.stage, Order.Stage.IN_WORK)
        self.assertEqual(self.own.settlement_status, Order.Settlement.OPEN)
        blocked = dispatcher.patch(
            f"/api/orders/{self.own.id}/lines/{line.id}/",
            {"name": "ТЕСТ чужое имя"},
            format="json",
        )
        self.assertEqual(blocked.status_code, 403)
        self.assertEqual(
            self.as_user(self.agent).post(
                f"/api/orders/{self.own.id}/ready/",
                {"kind": "assembled"},
                format="json",
            ).status_code,
            403,
        )
        marked = dispatcher.post(f"/api/orders/{self.own.id}/ready/", {"kind": "assembled"}, format="json")
        self.assertEqual(marked.status_code, 200, marked.data)
        self.assertIsNotNone(marked.data["assembled_at"])
        self.assertEqual(
            Notification.objects.filter(user=self.agent, order=self.own, text__contains="заказ собран").count(),
            1,
        )
        again = dispatcher.post(f"/api/orders/{self.own.id}/ready/", {"kind": "assembled"}, format="json")
        self.assertEqual(again.status_code, 200, again.data)
        self.assertEqual(
            Notification.objects.filter(user=self.agent, order=self.own, text__contains="заказ собран").count(),
            1,
        )
        transport = dispatcher.post(f"/api/orders/{self.own.id}/ready/", {"kind": "transport"}, format="json")
        self.assertEqual(transport.status_code, 200, transport.data)
        self.assertTrue(
            Notification.objects.filter(user=self.agent, order=self.own, text__contains="транспорт назначен").exists()
        )
        notes = self.as_user(self.agent).get("/api/notifications/")
        self.assertTrue(any("заказ собран" in item["text"] for item in notes.data["items"]))
        asked = dispatcher.post(
            f"/api/orders/{self.own.id}/change-request/",
            {"text": "ТЕСТ. Заменить венок"},
            format="json",
        )
        self.assertEqual(asked.status_code, 201, asked.data)
        self.assertTrue(
            Notification.objects.filter(user=self.director, order=self.own, text__contains="запрос на правку").exists()
        )
        counts = self.as_user(self.director).get("/api/menu-counts/")
        self.assertEqual(counts.status_code, 200, counts.data)
        self.assertGreaterEqual(counts.data["orders"], 1)

        moment = timezone.now()
        Assignment.objects.create(order=self.foreign, work_type="ТЕСТ Рейс", planned_start=moment, planned_end=moment)
        OrderChangeRequest.objects.create(order=self.foreign, author=self.agent, text="ТЕСТ. Не должно остаться")
        director = self.as_user(self.director)
        self.assertEqual(director.delete(f"/api/orders/{self.foreign.id}/").status_code, 204)
        listed = {row["id"] for row in director.get("/api/orders/").data["results"]}
        self.assertNotIn(self.foreign.id, listed)
        self.assertNotIn(
            self.foreign.id,
            {row["id"] for row in self.as_user(self.other).get("/api/orders/").data["results"]},
        )
        board = director.get("/api/dashboard/")
        admin_board = self.as_user(self.admin).get("/api/dashboard/")
        self.assertNotIn(self.foreign.id, {row["id"] for row in admin_board.data["split_queue"]})
        self.assertFalse(any(item["order_id"] == self.foreign.id for item in board.data["change_requests"]))
        self.assertNotIn(self.foreign.number, {row["order_number"] for row in board.data["assignments_today"]})
        stages = {row["value"]: row["count"] for row in board.data["orders_by_stage"]}
        self.assertEqual(stages["in_work"], 1)
        logistics = self.as_user(self.admin).get("/api/logistics/")
        self.assertEqual(logistics.status_code, 200, logistics.data)
        self.assertNotIn(self.foreign.id, {row["id"] for row in logistics.data["desk"]["new_orders"]})
        visible_runs = {row["order_number"] for row in logistics.data["assignments"]}
        visible_runs.update(row["order_number"] for row in logistics.data["unscheduled"])
        self.assertNotIn(self.foreign.number, visible_runs)

    def test_director_approves_discount_without_changing_stage_or_settings(self):
        client = self.as_user(self.admin)
        marked = client.patch(
            f"/api/orders/{self.own.id}/",
            {"discount_amount": "15.00", "large_order": True},
            format="json",
        )
        self.assertEqual(marked.status_code, 200, marked.data)
        self.assertEqual(marked.data["approval_state"], Order.Approval.PENDING)
        agent_edit = self.as_user(self.agent).patch(
            f"/api/orders/{self.own.id}/",
            {"discount_amount": "1.00"},
            format="json",
        )
        self.assertEqual(agent_edit.status_code, 403)
        stage = marked.data["stage"]
        director = self.as_user(self.director)
        self.assertEqual(director.patch("/api/automation/", {"items": []}, format="json").status_code, 403)
        self.assertEqual(director.get(f"/api/orders/{self.foreign.id}/").status_code, 200)
        filled = director.patch(
            f"/api/orders/{self.own.id}/",
            {"comment": "правка директора"},
            format="json",
        )
        self.assertEqual(filled.status_code, 200, filled.data)
        self.assertEqual(filled.data["comment"], "правка директора")
        self.assertEqual(filled.data["stage"], stage)
        locked = director.patch(
            f"/api/orders/{self.own.id}/",
            {"discount_amount": "1.00"},
            format="json",
        )
        self.assertEqual(locked.status_code, 403)
        decision = director.post(
            f"/api/orders/{self.own.id}/approval/",
            {"decision": "approved", "note": "ТЕСТ"},
            format="json",
        )
        self.assertEqual(decision.status_code, 200, decision.data)
        self.assertEqual(decision.data["approval_state"], Order.Approval.APPROVED)
        self.assertEqual(decision.data["stage"], stage)
        self.own.refresh_from_db()
        self.assertEqual(self.own.stage, stage)

    def test_admin_hands_order_to_favorit_and_transport(self):
        client = self.as_user(self.admin)
        goods = client.post(f"/api/orders/{self.own.id}/handoff/", {"target": "favorit"}, format="json")
        self.assertEqual(goods.status_code, 200, goods.data)
        self.assertEqual(goods.data["kind"], "goods")
        self.assertEqual(goods.data["contractor"]["name"], "ТЕСТ Фаворит")
        transport = client.post(
            f"/api/orders/{self.own.id}/handoff/",
            {"target": "transport", "contractor_code": "transport_1"},
            format="json",
        )
        self.assertEqual(transport.status_code, 200, transport.data)
        self.assertEqual(transport.data["kind"], "transport")
        agent = self.as_user(self.agent)
        seen = agent.get(f"/api/orders/{self.own.id}/")
        kinds = {item["kind"] for item in seen.data["assignments"]}
        self.assertIn("goods", kinds)
        self.assertIn("transport", kinds)
        self.assertEqual(agent.get("/api/logistics/").status_code, 403)
        self.assertEqual(agent.post(f"/api/orders/{self.own.id}/handoff/", {"target": "favorit"}, format="json").status_code, 403)
        from .models import Notification

        self.assertTrue(Notification.objects.filter(user=self.agent, order=self.own, text__contains="«Фаворит»").exists())
        self.assertTrue(Notification.objects.filter(user=self.director, order=self.own, text__contains="«Фаворит»").exists())
        self.assertFalse(Notification.objects.filter(user=self.admin, order=self.own, text__contains="«Фаворит»").exists())
        self.assertTrue(Notification.objects.filter(user=self.agent, order=self.own, text__contains="транспорт передан").exists())

    def test_director_hands_order_to_favorit_and_transport_and_notifies(self):
        from .models import Notification

        director = self.as_user(self.director)
        seen = director.get(f"/api/orders/{self.own.id}/")
        self.assertTrue(seen.data["access"]["handoff"])
        goods = director.post(f"/api/orders/{self.own.id}/handoff/", {"target": "favorit"}, format="json")
        self.assertEqual(goods.status_code, 200, goods.data)
        self.assertTrue(Notification.objects.filter(user=self.agent, order=self.own, text__contains="«Фаворит»").exists())
        self.assertTrue(Notification.objects.filter(user=self.admin, order=self.own, text__contains="«Фаворит»").exists())
        self.assertFalse(Notification.objects.filter(user=self.director, order=self.own, text__contains="«Фаворит»").exists())
        transport = director.post(
            f"/api/orders/{self.own.id}/handoff/",
            {"target": "transport", "contractor_code": "transport_1"},
            format="json",
        )
        self.assertEqual(transport.status_code, 200, transport.data)
        self.assertTrue(Notification.objects.filter(user=self.agent, order=self.own, text__contains="транспорт передан").exists())
        self.assertTrue(Notification.objects.filter(user=self.admin, order=self.own, text__contains="транспорт передан").exists())
        denied = self.as_user(self.dispatcher).post(
            f"/api/orders/{self.own.id}/handoff/", {"target": "favorit"}, format="json"
        )
        self.assertEqual(denied.status_code, 403)
        agent = self.as_user(self.agent)
        self.assertFalse(agent.get(f"/api/orders/{self.own.id}/").data["access"]["handoff"])
        self.assertEqual(agent.post(f"/api/orders/{self.own.id}/handoff/", {"target": "favorit"}, format="json").status_code, 403)

    def test_agent_sees_only_own_appeals_and_orders(self):
        open_appeal = Appeal.objects.create(
            number="ОБР-РОЛЬ-1", summary="ТЕСТ. Свободное", status=Appeal.Status.NEW, is_test=True
        )
        taken = Appeal.objects.create(
            number="ОБР-РОЛЬ-2",
            summary="ТЕСТ. Чужое",
            status=Appeal.Status.IN_PROGRESS,
            agent=self.other,
            is_test=True,
        )
        own_appeal = Appeal.objects.create(
            number="ОБР-РОЛЬ-3",
            summary="ТЕСТ. Своё",
            status=Appeal.Status.IN_PROGRESS,
            agent=self.agent,
            is_test=True,
        )
        client = self.as_user(self.agent)
        self.assertEqual(client.get(f"/api/appeals/{open_appeal.id}/").status_code, 404)
        self.assertEqual(client.post(f"/api/appeals/{open_appeal.id}/accept/").status_code, 404)
        self.assertEqual(client.get(f"/api/appeals/{taken.id}/").status_code, 404)
        self.assertEqual(client.get(f"/api/appeals/{own_appeal.id}/").status_code, 200)
        appeal_ids = {row["id"] for row in client.get("/api/appeals/").data["results"]}
        self.assertIn(own_appeal.id, appeal_ids)
        self.assertNotIn(open_appeal.id, appeal_ids)
        self.assertNotIn(taken.id, appeal_ids)
        waiting = Order.objects.create(number="ЗАК-ЖДЁТ", stage=Order.Stage.HANDED_TO_AGENT, agent=self.agent, is_test=True)
        self.assertEqual(client.get(f"/api/orders/{waiting.id}/").status_code, 200)
        self.assertEqual(self.as_user(self.admin).get(f"/api/orders/{waiting.id}/").status_code, 404)
        self.assertEqual(client.get(f"/api/orders/{self.own.id}/").status_code, 200)
        self.assertEqual(client.get(f"/api/orders/{self.foreign.id}/").status_code, 404)
        order_ids = {row["id"] for row in client.get("/api/orders/").data["results"]}
        self.assertIn(self.own.id, order_ids)
        self.assertNotIn(self.foreign.id, order_ids)
        self.assertEqual(self.as_user(self.dispatcher).get(f"/api/appeals/{open_appeal.id}/").status_code, 200)
        self.assertEqual(self.as_user(self.director).get(f"/api/appeals/{open_appeal.id}/").status_code, 200)
        self.assertEqual(self.as_user(self.admin).get(f"/api/appeals/{open_appeal.id}/").status_code, 404)
        self.assertEqual(self.as_user(self.admin).get("/api/calls/").status_code, 403)
        self.assertEqual(self.as_user(self.admin).get("/api/cash/").status_code, 403)

    def test_director_reconciles_and_closes_after_act_hint(self):
        from .models import Notification, Place

        morgue = Place.objects.create(name="ТЕСТ Морг", is_morgue=True, is_test=True)
        admin = self.as_user(self.admin)
        filled = admin.patch(
            f"/api/orders/{self.own.id}/",
            {
                "new_customer_name": "ТЕСТ Заказчик",
                "new_customer_phone": "+7 000 300-00-01",
                "new_deceased_name": "ТЕСТ Усопший",
                "birth_date": "1940-01-02",
                "death_date": "2026-10-30",
                "morgue_id": morgue.id,
                "belongings_delivery_at": "2026-11-02T08:00:00+03:00",
                "farewell_departure_at": "2026-11-02T12:00:00+03:00",
            },
            format="json",
        )
        self.assertEqual(filled.status_code, 200, filled.data)
        self.assertEqual(filled.data["customer_name"], "ТЕСТ Заказчик")
        self.assertEqual(filled.data["deceased"]["birth_date"], "1940-01-02")
        self.assertEqual(filled.data["morgue"]["id"], morgue.id)
        line = admin.post(
            f"/api/orders/{self.own.id}/lines/",
            {"name": "ТЕСТ Катафалк", "quantity": "1", "unit": "услуга", "price": "1000.00"},
            format="json",
        )
        self.assertEqual(line.status_code, 201, line.data)
        detail = admin.get(f"/api/orders/{self.own.id}/")
        self.assertEqual(detail.data["totals"]["paid"], "0.00")
        self.assertEqual(detail.data["totals"]["remainder"], "1000.00")
        self.assertEqual(admin.post(f"/api/orders/{self.own.id}/handoff/", {"target": "favorit"}, format="json").status_code, 200)
        marked = admin.post(
            f"/api/orders/{self.own.id}/milestone/",
            {"status": "goods_delivered"},
            format="json",
        )
        self.assertEqual(marked.status_code, 200, marked.data)
        self.assertEqual(marked.data["status"], "goods_delivered")
        note = Notification.objects.filter(user=self.agent, order=self.own, text__contains="Товар доставлен").first()
        self.assertIsNotNone(note)
        self.assertIn("Товар доставлен", note.text)
        early = admin.post(
            f"/api/orders/{self.own.id}/milestone/",
            {"status": "transport_assigned"},
            format="json",
        )
        self.assertEqual(early.status_code, 400)
        director = self.as_user(self.director)
        cash = self.as_user(self.agent).post(
            f"/api/orders/{self.own.id}/payments/",
            {
                "amount": "1000.00",
                "paid_on": "2026-11-02",
                "method": "cash",
                "confirmation_file": SimpleUploadedFile("till.txt", b"cash"),
            },
        )
        self.assertEqual(cash.status_code, 201, cash.data)
        self.own.refresh_from_db()
        self.assertEqual(self.own.settlement_status, Order.Settlement.SETTLED)
        self.assertEqual(self.own.stage, Order.Stage.HANDED_TO_CONTRACTORS)
        reconciled = director.post(f"/api/orders/{self.own.id}/payments/{cash.data['id']}/reconcile/")
        self.assertEqual(reconciled.status_code, 200, reconciled.data)
        self.assertTrue(reconciled.data["reconciled"])
        self.own.refresh_from_db()
        self.assertEqual(self.own.stage, Order.Stage.HANDED_TO_CONTRACTORS)
        before = director.get(f"/api/orders/{self.own.id}/")
        self.assertFalse(before.data["close_hints"]["act_attached"])
        closed = director.post(f"/api/orders/{self.own.id}/close/")
        self.assertEqual(closed.status_code, 200, closed.data)
        self.assertEqual(closed.data["stage"], Order.Stage.COMPLETED)

    def test_only_director_annuls_or_deletes(self):
        from .models import Notification

        agent = self.as_user(self.agent)
        self.assertEqual(agent.delete(f"/api/orders/{self.own.id}/").status_code, 403)
        asked = agent.post(
            f"/api/orders/{self.own.id}/cancellation-request/",
            {"reason": "ТЕСТ. Причина агента"},
            format="json",
        )
        self.assertEqual(asked.status_code, 200, asked.data)
        self.assertTrue(
            Notification.objects.filter(user=self.director, order=self.own, text__contains="аннуляцию").exists()
        )
        director = self.as_user(self.director)
        missing = director.post(f"/api/orders/{self.foreign.id}/annul/", {}, format="json")
        self.assertEqual(missing.status_code, 400)
        annulled = director.post(f"/api/orders/{self.own.id}/annul/", {}, format="json")
        self.assertEqual(annulled.status_code, 200, annulled.data)
        self.assertEqual(annulled.data["stage"], "cancelled")
        self.assertEqual(annulled.data["cancel_reason"], "ТЕСТ. Причина агента")
        self.assertEqual(annulled.data["cancellation_state"], "none")
        again = agent.post(
            f"/api/orders/{self.own.id}/cancellation-request/",
            {"reason": "ТЕСТ. Повтор"},
            format="json",
        )
        self.assertEqual(again.status_code, 403)
        self.assertEqual(agent.get(f"/api/orders/{self.own.id}/").status_code, 403)
        listed = agent.get("/api/orders/")
        self.assertIn(self.own.id, {row["id"] for row in listed.data["results"]})
        removed = director.delete(f"/api/orders/{self.foreign.id}/")
        self.assertEqual(removed.status_code, 204)
        self.assertEqual(director.get(f"/api/orders/{self.foreign.id}/").status_code, 404)
        self.assertEqual(agent.get(f"/api/orders/{self.foreign.id}/").status_code, 404)

    def test_deleted_order_leaves_every_section_and_cancellation_notices(self):
        from .models import Contact, Notification, OrderContact, OrderLine, StaffTask

        OrderLine.objects.create(order=self.foreign, name="ТЕСТ Позиция", quantity=1, price="500.00")
        contact = Contact.objects.create(full_name="ТЕСТ Заказчик удаления", phone="+7 000 777-00-09", is_test=True)
        OrderContact.objects.create(order=self.foreign, contact=contact, role=OrderContact.Role.CUSTOMER)
        StaffTask.objects.create(title="ТЕСТ Задача удалённого заказа", order=self.foreign, assignee=self.director, is_test=True)
        agent = self.as_user(self.agent)
        asked = agent.post(
            f"/api/orders/{self.foreign.id}/cancellation-request/",
            {"reason": "ТЕСТ. Удалить вместе с уведомлением"},
            format="json",
        )
        self.assertEqual(asked.status_code, 404)
        asked = self.as_user(self.dispatcher).post(
            f"/api/orders/{self.foreign.id}/cancellation-request/",
            {"reason": "ТЕСТ. Удалить вместе с уведомлением"},
            format="json",
        )
        self.assertEqual(asked.status_code, 200, asked.data)
        director = self.as_user(self.director)
        self.assertTrue(
            Notification.objects.filter(user=self.director, order=self.foreign, text__contains="аннуляцию").exists()
        )
        removed = director.delete(f"/api/orders/{self.foreign.id}/")
        self.assertEqual(removed.status_code, 204)
        self.assertFalse(Notification.objects.filter(order=self.foreign).exists())
        notes = director.get("/api/notifications/")
        self.assertEqual(notes.status_code, 200, notes.data)
        self.assertFalse(any(item["order_id"] == self.foreign.id for item in notes.data["items"]))
        self.assertFalse(any("аннул" in item["text"].lower() for item in notes.data["items"]))
        board = director.get("/api/dashboard/")
        self.assertEqual(board.status_code, 200, board.data)
        self.assertFalse(any(item["id"] == self.foreign.id for item in board.data["cancellation_requests"]))
        self.assertNotIn(self.foreign.id, {row["id"] for row in director.get("/api/orders/").data["results"]})
        self.assertEqual(director.get(f"/api/orders/{self.foreign.id}/").status_code, 404)
        card = director.get(f"/api/contacts/{contact.id}/")
        self.assertEqual(card.status_code, 200, card.data)
        self.assertNotIn(self.foreign.id, {row["id"] for row in card.data["linked_orders"]})
        tasks = director.get("/api/tasks/")
        self.assertNotIn(self.foreign.id, {row["order"] for row in tasks.data["results"] if row.get("order")})
        logistics = self.as_user(self.admin).get("/api/logistics/")
        self.assertNotIn(self.foreign.id, {row["id"] for row in logistics.data["desk"]["new_orders"]})
        self.assertEqual(self.as_user(self.agent).get(f"/api/orders/{self.foreign.id}/").status_code, 404)

    def test_director_paid_and_completed_reach_the_agent(self):
        from .models import Notification, OrderLine, Payment

        OrderLine.objects.create(order=self.own, name="ТЕСТ Венок", quantity=1, price="1000.00")
        agent = self.as_user(self.agent)
        director = self.as_user(self.director)
        self.assertEqual(agent.post(f"/api/orders/{self.own.id}/paid/", {}, format="json").status_code, 403)
        self.assertEqual(
            self.as_user(self.dispatcher).post(f"/api/orders/{self.own.id}/paid/", {}, format="json").status_code,
            403,
        )
        self.assertEqual(self.as_user(self.admin).post(f"/api/orders/{self.own.id}/close/").status_code, 403)
        paid = director.post(f"/api/orders/{self.own.id}/paid/", {}, format="json")
        self.assertEqual(paid.status_code, 200, paid.data)
        self.assertEqual(paid.data["settlement_status"], Order.Settlement.SETTLED)
        self.assertEqual(paid.data["settlement_label"], "Оплачено")
        self.assertEqual(Payment.objects.filter(order=self.own).count(), 1)
        self.assertTrue(Notification.objects.filter(user=self.agent, order=self.own, text__contains="оплачен").exists())
        again = director.post(f"/api/orders/{self.own.id}/paid/", {}, format="json")
        self.assertEqual(again.status_code, 200, again.data)
        self.assertEqual(Payment.objects.filter(order=self.own).count(), 1)
        self.assertEqual(
            Notification.objects.filter(user=self.agent, order=self.own, text__contains="оплачен").count(),
            1,
        )
        seen = agent.get(f"/api/orders/{self.own.id}/")
        self.assertEqual(seen.status_code, 200, seen.data)
        self.assertEqual(seen.data["settlement_status"], Order.Settlement.SETTLED)
        closed = director.post(f"/api/orders/{self.own.id}/close/")
        self.assertEqual(closed.status_code, 200, closed.data)
        self.assertEqual(closed.data["stage"], Order.Stage.COMPLETED)
        self.assertTrue(Notification.objects.filter(user=self.agent, order=self.own, text__contains="выполнен").exists())
        repeat = director.post(f"/api/orders/{self.own.id}/close/")
        self.assertEqual(repeat.status_code, 200, repeat.data)
        self.assertEqual(
            Notification.objects.filter(user=self.agent, order=self.own, text__contains="выполнен").count(),
            1,
        )

    def test_checkout_hides_the_form_until_the_director_opens_it(self):
        from decimal import Decimal

        from .models import Place, Product

        product = Product.objects.create(
            name="ТЕСТ Венок из каталога",
            default_price=Decimal("13000.00"),
            options={"heights": [{"name": "130 см", "price": "13000.00"}]},
            is_test=True,
        )
        dispatcher = self.as_user(self.dispatcher)
        logistician = self.as_user(self.admin)
        director = self.as_user(self.director)
        agent = self.as_user(self.agent)
        draft = dispatcher.patch(
            f"/api/orders/{self.own.id}/",
            {"client_address": "ТЕСТ улица"},
            format="json",
        )
        self.assertEqual(draft.status_code, 200, draft.data)
        self.assertFalse(draft.data["checked_out"])
        priced = dispatcher.post(
            f"/api/orders/{self.own.id}/lines/",
            {"product_id": product.id, "height": "130 см", "price": "1.00", "name": "Другое"},
            format="json",
        )
        self.assertEqual(priced.status_code, 201, priced.data)
        self.assertEqual(priced.data["name"], "ТЕСТ Венок из каталога (130 см)")
        self.assertEqual(priced.data["price"], "13000.00")
        free = dispatcher.post(
            f"/api/orders/{self.own.id}/lines/",
            {"name": "Своя позиция", "quantity": "1", "price": "10.00"},
            format="json",
        )
        self.assertEqual(free.status_code, 400)
        service = dispatcher.post(
            f"/api/orders/{self.own.id}/lines/",
            {"name": "Услуги по погребению. Пакет №1", "quantity": "2", "price": "1.00"},
            format="json",
        )
        self.assertEqual(service.status_code, 201, service.data)
        self.assertEqual(service.data["name"], "Услуги по погребению. Пакет №1")
        self.assertEqual(service.data["price"], "4000.00")
        self.assertEqual(service.data["amount"], "8000.00")
        self.assertEqual(
            logistician.patch(
                f"/api/orders/{self.own.id}/lines/{service.data['id']}/",
                {"price": "10.00"},
                format="json",
            ).status_code,
            403,
        )
        kept = logistician.patch(
            f"/api/orders/{self.own.id}/lines/{service.data['id']}/",
            {"quantity": "3"},
            format="json",
        )
        self.assertEqual(kept.status_code, 200, kept.data)
        self.assertEqual(kept.data["price"], "4000.00")
        self.assertEqual(kept.data["amount"], "12000.00")
        catalog = director.get("/api/directories/services/")
        self.assertEqual(catalog.status_code, 200, catalog.data)
        names = [item["name"] for group in catalog.data for item in group["items"]]
        self.assertIn("Услуги по погребению. Пакет №1", names)
        self.assertIn("Услуги по погребению. Пакет ВИП", names)
        vip = next(item for group in catalog.data for item in group["items"] if item["name"] == "Услуги по погребению. Пакет ВИП")
        self.assertEqual(vip["price"], "50000.00")
        distance = next(item for group in catalog.data for item in group["items"] if item["name"] == "Перевозка транспортом за пределами КАД")
        self.assertEqual(distance["price"], "75.00")
        route = next(item for group in catalog.data for item in group["items"] if item["name"] == "Маршрут 2 П8 (морг — П8 — крематорий)")
        self.assertEqual(route["price"], "18000.00")
        package = next(item for group in catalog.data for item in group["items"] if item["name"] == "Услуги по погребению. Пакет №1")
        self.assertEqual(package["price"], "4000.00")
        self.assertEqual(distance["unit"], "км")
        self.assertEqual(dispatcher.get("/api/directories/services/").status_code, 403)
        self.assertEqual(agent.get("/api/directories/services/").status_code, 200)
        refused = agent.post(f"/api/orders/{self.own.id}/finish/", {}, format="json")
        self.assertEqual(refused.status_code, 403)
        finished = dispatcher.post(f"/api/orders/{self.own.id}/finish/", {}, format="json")
        self.assertEqual(finished.status_code, 200, finished.data)
        self.assertTrue(finished.data["checked_out"])
        self.assertFalse(finished.data["access"]["edit_summary"])
        self.assertFalse(finished.data["access"]["edit_lines"])
        self.assertFalse(finished.data["access"]["add_lines"])
        self.assertTrue(finished.data["access"]["request_change"])
        self.assertTrue(finished.data["access"]["edit_logistics"])
        locked = dispatcher.patch(
            f"/api/orders/{self.own.id}/",
            {"client_address": "ТЕСТ другой адрес"},
            format="json",
        )
        self.assertEqual(locked.status_code, 403)
        self.assertEqual(logistician.post(f"/api/orders/{self.own.id}/lines/", {"product_id": product.id, "height": "130 см"}, format="json").status_code, 403)
        asked = logistician.post(
            f"/api/orders/{self.own.id}/change-request/",
            {"text": "ТЕСТ. Поменять венок"},
            format="json",
        )
        self.assertEqual(asked.status_code, 201, asked.data)
        closed = director.patch(
            f"/api/orders/{self.own.id}/",
            {"client_address": "ТЕСТ правка директора"},
            format="json",
        )
        self.assertEqual(closed.status_code, 403)
        self.assertEqual(dispatcher.post(f"/api/orders/{self.own.id}/editing/", {"open": True}, format="json").status_code, 403)
        opened = director.post(f"/api/orders/{self.own.id}/editing/", {"open": True}, format="json")
        self.assertEqual(opened.status_code, 200, opened.data)
        self.assertTrue(opened.data["editing_open"])
        self.assertTrue(opened.data["access"]["edit_lines"])
        self.assertFalse(logistician.get(f"/api/orders/{self.own.id}/").data["access"]["edit_lines"])
        edited = director.patch(
            f"/api/orders/{self.own.id}/",
            {"client_address": "ТЕСТ правка директора"},
            format="json",
        )
        self.assertEqual(edited.status_code, 200, edited.data)
        added = director.post(
            f"/api/orders/{self.own.id}/lines/",
            {"product_id": product.id, "height": "130 см", "price": "1.00"},
            format="json",
        )
        self.assertEqual(added.status_code, 201, added.data)
        self.assertEqual(added.data["price"], "1.00")
        custom = director.post(
            f"/api/orders/{self.own.id}/lines/",
            {"name": "Услуги по погребению. Пакет №2", "quantity": "1", "price": "7100.00"},
            format="json",
        )
        self.assertEqual(custom.status_code, 201, custom.data)
        self.assertEqual(custom.data["price"], "7100.00")
        revised = director.patch(
            f"/api/orders/{self.own.id}/lines/{custom.data['id']}/",
            {"quantity": "2", "price": "7200.00"},
            format="json",
        )
        self.assertEqual(revised.status_code, 200, revised.data)
        self.assertEqual(revised.data["price"], "7200.00")
        self.assertEqual(revised.data["amount"], "14400.00")
        kilometers = director.post(
            f"/api/orders/{self.own.id}/lines/",
            {"name": "Перевозка транспортом за пределами КАД", "quantity": "12"},
            format="json",
        )
        self.assertEqual(kilometers.status_code, 201, kilometers.data)
        self.assertEqual(kilometers.data["unit"], "км")
        self.assertEqual(kilometers.data["price"], "75.00")
        self.assertEqual(kilometers.data["amount"], "900.00")
        removed = director.delete(f"/api/orders/{self.own.id}/lines/{priced.data['id']}/")
        self.assertEqual(removed.status_code, 204)
        shut = director.post(f"/api/orders/{self.own.id}/editing/", {"open": False}, format="json")
        self.assertEqual(shut.status_code, 200, shut.data)
        self.assertFalse(shut.data["editing_open"])
        self.assertEqual(
            director.patch(f"/api/orders/{self.own.id}/", {"comment": "ТЕСТ снова"}, format="json").status_code,
            403,
        )
        morgue = Place.objects.create(name="ТЕСТ Морг правки", is_morgue=True, is_test=True)
        morgue_change = agent.patch(f"/api/orders/{self.own.id}/", {"morgue_id": morgue.id}, format="json")
        self.assertEqual(morgue_change.status_code, 403)

    def test_director_report_colors_orders_and_hides_them_from_other_roles(self):
        from django.utils import timezone

        from .models import Deceased, Place

        self.own.stage = Order.Stage.CANCELLED
        self.own.client_address = "ТЕСТ улица"
        self.own.morgue = Place.objects.create(name="ТЕСТ Морг сводки", is_morgue=True, is_test=True)
        self.own.deceased = Deceased.objects.create(full_name="ТЕСТ Усопший Иван Иванович", is_test=True)
        self.own.save(update_fields=["stage", "client_address", "morgue", "deceased"])
        self.foreign.deleted_at = timezone.now()
        self.foreign.save(update_fields=["deleted_at"])
        director = self.as_user(self.director)
        board = director.get("/api/dashboard/")
        self.assertEqual(board.status_code, 200, board.data)
        orders = {row["id"]: row for row in board.data["desk_orders"]}
        self.assertIn(self.own.id, orders)
        self.assertNotIn(self.foreign.id, orders)
        self.assertEqual(orders[self.own.id]["tone"], "red")
        self.assertEqual(orders[self.own.id]["morgue"], "ТЕСТ Морг сводки")
        self.assertNotIn("address", orders[self.own.id])
        self.assertNotIn("ТЕСТ улица", str(orders[self.own.id]))
        self.assertEqual(orders[self.own.id]["deceased_short"], "ТЕСТ У. И. И.")
        names = {row["agent_id"] for row in board.data["agent_rating"]}
        self.assertIn(self.agent.id, names)
        self.assertNotIn("desk_orders", self.as_user(self.agent).get("/api/dashboard/").data)
        self.assertNotIn("desk_orders", self.as_user(self.dispatcher).get("/api/dashboard/").data)
        self.assertNotIn("agent_rating", self.as_user(self.admin).get("/api/dashboard/").data)

    def test_new_lead_opens_deal_and_ten_minute_callback(self):
        source = AppealSource.objects.create(name="ТЕСТ Сайт сделки", is_test=True)
        Funnel.objects.create(name="ТЕСТ Воронка сайта сделки", source=source, is_test=True)
        client = self.as_user(self.dispatcher)
        created = client.post(
            "/api/appeals/",
            {
                "summary": "ТЕСТ. Лид с сайта",
                "phone": "+7 000 333-00-01",
                "source_id": source.id,
                "is_test": True,
            },
            format="json",
        )
        self.assertEqual(created.status_code, 201, created.data)
        callback = StaffTask.objects.get(appeal_id=created.data["id"], kind=StaffTask.Kind.CALLBACK)
        self.assertEqual(callback.title, f"Перезвонить по {created.data['number']}")
        self.assertEqual(callback.assignee_id, self.dispatcher.id)
        remaining = callback.due_at - timezone.now()
        self.assertGreater(remaining, timedelta(minutes=8))
        self.assertLess(remaining, timedelta(minutes=12))
        deal = Deal.objects.get(appeal_id=created.data["id"])
        self.assertEqual(deal.stage, Deal.Stage.NEW)
        self.assertEqual(deal.funnel.source_id, source.id)
        self.assertEqual(deal.outcome, "")
        order = client.post(f"/api/appeals/{created.data['id']}/create-order/", {}, format="json")
        self.assertEqual(order.status_code, 201, order.data)
        self.assertEqual(order.data["stage"], Order.Stage.CREATED)
        deal.refresh_from_db()
        self.assertEqual(deal.stage, Deal.Stage.NEW)
        handed = client.patch(
            f"/api/deals/{deal.id}/",
            {"stage": "handed_to_agent", "agent_id": self.agent.id},
            format="json",
        )
        self.assertEqual(handed.status_code, 200, handed.data)
        self.assertEqual(handed.data["stage"], Deal.Stage.HANDED)
        order_row = Order.objects.get(pk=order.data["id"])
        self.assertEqual(order_row.stage, Order.Stage.CREATED)
        closed = client.patch(f"/api/deals/{deal.id}/", {"stage": "closed"}, format="json")
        self.assertEqual(closed.status_code, 400)
        done = client.patch(
            f"/api/deals/{deal.id}/",
            {"stage": "closed", "outcome": "success"},
            format="json",
        )
        self.assertEqual(done.status_code, 200, done.data)
        self.assertEqual(done.data["outcome"], "success")
        self.assertEqual(done.data["outcome_label"], "Успех")

    def test_agent_sees_only_own_deal(self):
        source = AppealSource.objects.create(name="ТЕСТ Общий источник", is_test=True)
        funnel = Funnel.objects.get(is_default=True)
        own = Deal.objects.create(
            number="СДЕЛ-ТЕСТ-1",
            funnel=funnel,
            source=source,
            agent=self.agent,
            stage=Deal.Stage.IN_PROGRESS,
            title="ТЕСТ своя",
            is_test=True,
        )
        foreign = Deal.objects.create(
            number="СДЕЛ-ТЕСТ-2",
            funnel=funnel,
            agent=self.other,
            stage=Deal.Stage.PAYMENT,
            title="ТЕСТ чужая",
            is_test=True,
        )
        pool = Deal.objects.create(
            number="СДЕЛ-ТЕСТ-3",
            funnel=funnel,
            stage=Deal.Stage.NEW,
            title="ТЕСТ общая",
            is_test=True,
        )
        agent = self.as_user(self.agent)
        self.assertEqual(agent.get(f"/api/deals/{own.id}/").status_code, 200)
        self.assertEqual(agent.get(f"/api/deals/{foreign.id}/").status_code, 404)
        self.assertEqual(agent.get(f"/api/deals/{pool.id}/").status_code, 404)
        deal_ids = {row["id"] for row in agent.get("/api/deals/").data["results"]}
        self.assertIn(own.id, deal_ids)
        self.assertNotIn(foreign.id, deal_ids)
        self.assertNotIn(pool.id, deal_ids)
        self.assertEqual(self.as_user(self.dispatcher).get(f"/api/deals/{foreign.id}/").status_code, 200)
        self.assertEqual(agent.get("/api/calls/").status_code, 403)

    def test_missed_call_creates_lead_and_recording_needs_auth(self):
        source = AppealSource.objects.create(name="ТЕСТ Линия", is_test=True)
        client = self.as_user(self.dispatcher)
        incoming = client.post(
            "/api/calls/",
            {"direction": "incoming", "phone": "+7 000 444-00-01", "is_test": True, "note": "ТЕСТ. Дозвонились"},
            format="multipart",
        )
        self.assertEqual(incoming.status_code, 201, incoming.data)
        self.assertIsNone(incoming.data["appeal"])
        self.assertEqual(Appeal.objects.filter(phone__contains="444").count(), 0)
        missed = client.post(
            "/api/calls/",
            {
                "direction": "missed",
                "phone": "+7 000 444-00-02",
                "person_name": "ТЕСТ Пропущенный",
                "source_id": source.id,
                "is_test": True,
                "recording": SimpleUploadedFile("talk.txt", b"not-a-real-recording"),
            },
            format="multipart",
        )
        self.assertEqual(missed.status_code, 201, missed.data)
        self.assertIsNotNone(missed.data["appeal"])
        self.assertTrue(missed.data["download_url"])
        appeal = Appeal.objects.get(pk=missed.data["appeal"]["id"])
        self.assertEqual(appeal.channel, Appeal.Channel.CALL)
        self.assertEqual(appeal.source_id, source.id)
        self.assertTrue(StaffTask.objects.filter(appeal=appeal, kind=StaffTask.Kind.CALLBACK).exists())
        self.assertTrue(Deal.objects.filter(appeal=appeal, stage=Deal.Stage.NEW).exists())
        file_url = missed.data["download_url"]
        self.assertEqual(APIClient().get(file_url).status_code, 401)
        self.assertEqual(self.as_user(self.agent).get(file_url).status_code, 403)
        downloaded = client.get(file_url)
        self.assertEqual(downloaded.status_code, 200)
        self.assertEqual(b"".join(downloaded.streaming_content), b"not-a-real-recording")
        board = client.get("/api/calls/?direction=missed")
        self.assertEqual(board.status_code, 200, board.data)
        self.assertFalse(board.data["telephony_connected"])
        self.assertEqual(board.data["queue"], [])
        self.assertEqual(len(board.data["journal"]), 1)
        self.assertEqual(board.data["journal"][0]["direction"], Call.Direction.MISSED)

    def test_client_card_keeps_company_source_and_appeal_history(self):
        source = AppealSource.objects.create(name="ТЕСТ Источник клиента", is_test=True)
        company = self.as_user(self.dispatcher).post(
            "/api/companies/",
            {"name": "ТЕСТ Компания клиента", "source_id": source.id, "is_test": True},
            format="json",
        )
        self.assertEqual(company.status_code, 201, company.data)
        contact = self.as_user(self.dispatcher).post(
            "/api/contacts/",
            {
                "full_name": "ТЕСТ Клиент",
                "phone": "+7 000 555-00-01",
                "company_id": company.data["id"],
                "source_id": source.id,
                "is_test": True,
            },
            format="json",
        )
        self.assertEqual(contact.status_code, 201, contact.data)
        appeal = self.as_user(self.dispatcher).post(
            "/api/appeals/",
            {
                "phone": "+7 000 555-00-01",
                "person_name": "ТЕСТ Клиент",
                "summary": "ТЕСТ. История",
                "source_id": source.id,
                "is_test": True,
            },
            format="json",
        )
        self.assertEqual(appeal.status_code, 201, appeal.data)
        card = self.as_user(self.dispatcher).get(f"/api/contacts/{contact.data['id']}/")
        self.assertEqual(card.status_code, 200, card.data)
        self.assertEqual(card.data["company"]["name"], "ТЕСТ Компания клиента")
        self.assertEqual(card.data["source"]["name"], "ТЕСТ Источник клиента")
        self.assertEqual(card.data["appeals"][0]["source"]["name"], "ТЕСТ Источник клиента")
        office = self.as_user(self.dispatcher).get(f"/api/companies/{company.data['id']}/")
        self.assertEqual(office.data["contacts"][0]["full_name"], "ТЕСТ Клиент")
        self.assertEqual(office.data["appeals"][0]["number"], appeal.data["number"])
        hidden = self.as_user(self.other).get(f"/api/companies/{company.data['id']}/")
        self.assertEqual(hidden.status_code, 404)
        self.assertTrue(Funnel.objects.filter(is_default=True, name="ТЕСТ Общая").exists())

    def test_dispatcher_hands_appeal_without_showing_phone_to_agent(self):
        from .models import Notification, StaffProfile

        StaffProfile.objects.create(user=self.agent, region="ТЕСТ Регион 1", specialization="ТЕСТ Организация")
        StaffProfile.objects.create(user=self.other, region="ТЕСТ Регион 2", specialization="ТЕСТ Выезд")
        dispatcher = self.as_user(self.dispatcher)
        created = dispatcher.post(
            "/api/appeals/",
            {
                "phone": "+7 000 888-00-01",
                "person_name": "ТЕСТ Заказчик",
                "summary": "ТЕСТ. Передача +7 000 888-00-01",
                "is_test": True,
            },
            format="json",
        )
        self.assertEqual(created.status_code, 201, created.data)
        self.assertFalse(created.data["phone_withheld"])
        board = dispatcher.get("/api/distribution/")
        self.assertEqual(board.status_code, 200, board.data)
        self.assertTrue(any(item["id"] == created.data["id"] for item in board.data["queue"]))
        agent_row = next(item for item in board.data["agents"] if item["id"] == self.agent.id)
        self.assertEqual(agent_row["region"], "ТЕСТ Регион 1")
        self.assertEqual(agent_row["specialization"], "ТЕСТ Организация")
        self.assertIn("open_orders", agent_row)
        self.assertIn("open_appeals", agent_row)
        assigned = dispatcher.patch(
            f"/api/appeals/{created.data['id']}/",
            {"agent_id": self.agent.id},
            format="json",
        )
        self.assertEqual(assigned.status_code, 200, assigned.data)
        self.assertTrue(assigned.data["phone_withheld"])
        self.assertIn("888", assigned.data["phone"])
        refreshed = dispatcher.get("/api/distribution/")
        self.assertFalse(any(item["id"] == created.data["id"] for item in refreshed.data["queue"]))
        agent = self.as_user(self.agent)
        hidden = agent.get(f"/api/appeals/{created.data['id']}/")
        self.assertEqual(hidden.status_code, 200, hidden.data)
        self.assertEqual(hidden.data["phone"], "")
        self.assertTrue(hidden.data["phone_hidden"])
        self.assertNotIn("888", hidden.data["summary"])
        self.assertEqual(self.as_user(self.other).get(f"/api/appeals/{created.data['id']}/").status_code, 404)
        called = agent.post(f"/api/appeals/{created.data['id']}/will-call/", {}, format="json")
        self.assertEqual(called.status_code, 200, called.data)
        self.assertEqual(called.data["phone"], "")
        self.assertIsNotNone(called.data["will_call_at"])
        self.assertTrue(Notification.objects.filter(user=self.dispatcher, text__contains="позвонит").exists())
        own = agent.post(
            "/api/appeals/",
            {"phone": "+7 000 888-00-02", "summary": "ТЕСТ. У заказчика", "is_test": True},
            format="json",
        )
        self.assertEqual(own.status_code, 201, own.data)
        self.assertIn("888", own.data["phone"])
        self.assertFalse(own.data["phone_withheld"])
        made = dispatcher.post(
            f"/api/appeals/{created.data['id']}/create-order/",
            {"contact_mode": "new"},
            format="json",
        )
        self.assertEqual(made.status_code, 201, made.data)
        self.assertEqual(made.data["stage"], Order.Stage.HANDED_TO_AGENT)
        self.assertIn("888", made.data["customer_phone"])
        seen = agent.get(f"/api/orders/{made.data['id']}/")
        self.assertEqual(seen.status_code, 200, seen.data)
        self.assertEqual(seen.data["customer_phone"], "")
        self.assertTrue(seen.data["phone_hidden"])
        self.assertEqual(seen.data["stage"], Order.Stage.HANDED_TO_AGENT)
        self.assertFalse(seen.data["access"]["close_order"])
        self.assertEqual(agent.get(f"/api/orders/{self.foreign.id}/").status_code, 404)
        kept = agent.patch(
            f"/api/orders/{made.data['id']}/",
            {"comment": "ТЕСТ. Карточка без номера"},
            format="json",
        )
        self.assertEqual(kept.status_code, 200, kept.data)
        self.assertEqual(kept.data["comment"], "ТЕСТ. Карточка без номера")
        self.assertEqual(
            agent.patch(
                f"/api/orders/{made.data['id']}/",
                {"comment": "ТЕСТ. Переписать комментарий"},
                format="json",
            ).status_code,
            403,
        )
        still = dispatcher.get(f"/api/orders/{made.data['id']}/")
        self.assertIn("888", still.data["customer_phone"])

    def test_repeat_recommendation_agent_lead_and_paid_status(self):
        from datetime import timedelta

        from django.utils import timezone

        from .models import AutomationSetting, Contact, Notification

        contact = Contact.objects.create(full_name="ТЕСТ Рекомендатель", phone="+7 000 321-00-01", is_test=True)
        Order.objects.create(
            number="ЗАК-ПОВТОР",
            agent=self.agent,
            is_test=True,
            appeal=Appeal.objects.create(
                number="ОБР-ПОВТОР",
                phone="+7 000 321-00-02",
                summary="ТЕСТ. Прошлый",
                status=Appeal.Status.ORDER_CREATED,
                is_test=True,
            ),
        )
        dispatcher = self.as_user(self.dispatcher)
        created = dispatcher.post(
            "/api/appeals/",
            {"phone": "+7 000 321-00-02", "summary": "ТЕСТ. Снова", "is_test": True},
            format="json",
        )
        self.assertEqual(created.status_code, 201, created.data)
        self.assertTrue(created.data["is_repeat"])
        self.assertTrue(created.data["possible_matches"]["orders"])
        recommended = dispatcher.patch(
            f"/api/appeals/{created.data['id']}/",
            {"recommender_id": contact.id},
            format="json",
        )
        self.assertEqual(recommended.status_code, 200, recommended.data)
        self.assertEqual(recommended.data["source"]["name"], "Рекомендация")
        self.assertEqual(recommended.data["recommender"]["name"], "ТЕСТ Рекомендатель")
        agent = self.as_user(self.agent)
        own = agent.post(
            "/api/appeals/",
            {"phone": "+7 000 321-00-09", "summary": "ТЕСТ. Заявка агента", "is_test": True},
            format="json",
        )
        self.assertEqual(own.status_code, 201, own.data)
        self.assertEqual(own.data["source"]["name"], "Агент")
        self.assertEqual(own.data["agent"]["id"], self.agent.id)
        self.assertEqual(own.data["attracted_by"]["id"], self.agent.id)
        self.assertEqual(self.as_user(self.director).get(f"/api/appeals/{own.data['id']}/").status_code, 200)
        self.assertEqual(self.as_user(self.admin).get(f"/api/appeals/{own.data['id']}/").status_code, 404)
        order = Order.objects.create(number="ЗАК-ОПЛАТА", agent=self.agent, stage=Order.Stage.IN_WORK, is_test=True)
        line = self.as_user(self.admin).post(
            f"/api/orders/{order.id}/lines/",
            {"name": "ТЕСТ Гроб", "quantity": "1", "price": "100.00"},
            format="json",
        )
        self.assertEqual(line.status_code, 201, line.data)
        paid = agent.post(
            f"/api/orders/{order.id}/payments/",
            {
                "amount": "40.00",
                "paid_on": "2026-11-02",
                "method": "cash",
                "confirmation_file": SimpleUploadedFile("part.txt", b"cash"),
            },
        )
        self.assertEqual(paid.status_code, 201, paid.data)
        order.refresh_from_db()
        self.assertEqual(order.stage, Order.Stage.PAID)
        detail = agent.get(f"/api/orders/{order.id}/")
        self.assertEqual(detail.data["stage_label"], "Оплачен частично")
        setting = AutomationSetting.objects.get(code="agent_accept_minutes")
        self.assertIsNone(setting.minutes)
        waiting = Appeal.objects.create(
            number="ОБР-ЖДЁТ",
            summary="ТЕСТ. Ждёт принятия",
            status=Appeal.Status.NEW,
            agent=self.agent,
            assigned_at=timezone.now() - timedelta(minutes=30),
            is_test=True,
        )
        self.assertEqual(dispatcher.get("/api/distribution/").status_code, 200)
        waiting.refresh_from_db()
        self.assertEqual(waiting.agent_id, self.agent.id)
        setting.minutes = 10
        setting.save(update_fields=["minutes"])
        board = dispatcher.get("/api/distribution/")
        self.assertEqual(board.status_code, 200, board.data)
        waiting.refresh_from_db()
        self.assertNotEqual(waiting.agent_id, self.agent.id)
        self.assertTrue(Notification.objects.filter(user=self.dispatcher, text__contains="не принята").exists())
        kpi = agent.get("/api/kpi/")
        self.assertEqual(kpi.status_code, 200, kpi.data)
        self.assertEqual(kpi.data["scope"], "own")
        cash = agent.get("/api/cash/")
        self.assertEqual(cash.status_code, 200, cash.data)
        self.assertIn("40.00", cash.data["total"])

    def test_logistician_desk_forms_tasks_and_moves_refused_transport(self):
        from .models import Notification, OrderLine, Place, StaffProfile

        Contractor.objects.get_or_create(
            code="transport_2",
            defaults={"name": "ТЕСТ Транспортная компания 2", "is_test": True},
        )
        morgue = Place.objects.create(name="ТЕСТ Морг", address="ТЕСТ улица 1", is_morgue=True, is_test=True)
        farewell = Place.objects.create(name="ТЕСТ Кладбище", address="ТЕСТ улица 2", is_test=True)
        StaffProfile.objects.create(user=self.agent, phone="+7 000 200-00-11")
        self.own.morgue = morgue
        self.own.planned_place = farewell
        self.own.belongings_delivery_at = timezone.now()
        self.own.farewell_departure_at = timezone.now()
        self.own.save()
        OrderLine.objects.create(order=self.own, name="ТЕСТ Венок", quantity="2", unit="шт.", price="10.00")
        OrderLine.objects.create(order=self.own, name="ТЕСТ Катафалк", quantity="1", unit="услуга", price="10.00")
        admin = self.as_user(self.admin)
        desk = admin.get("/api/logistics/")
        self.assertEqual(desk.status_code, 200, desk.data)
        self.assertIn(self.own.id, {row["id"] for row in desk.data["desk"]["new_orders"]})
        self.assertIsNone(desk.data["desk"]["accept_limit_minutes"])
        goods = admin.post(f"/api/orders/{self.own.id}/handoff/", {"target": "favorit"}, format="json")
        self.assertEqual(goods.status_code, 200, goods.data)
        self.assertEqual(goods.data["accept_state"], "pending")
        names = [item["name"] for item in goods.data["task_brief"]["goods"]]
        self.assertEqual(names, ["ТЕСТ Венок"])
        self.assertIn("ТЕСТ Морг", goods.data["task_brief"]["morgue"])
        self.assertEqual(goods.data["task_brief"]["agent"]["phone"], "+7 000 200-00-11")
        transport = admin.post(
            f"/api/orders/{self.own.id}/handoff/",
            {"target": "transport", "contractor_code": "transport_1"},
            format="json",
        )
        self.assertEqual(transport.status_code, 200, transport.data)
        self.assertEqual(transport.data["task_brief"]["hearse"][0]["name"], "ТЕСТ Катафалк")
        self.assertIn("→", transport.data["task_brief"]["route"])
        self.assertEqual(transport.data["task_brief"]["agent"]["name"], "ТЕСТ agent-user")
        gone = admin.get("/api/logistics/")
        self.assertNotIn(self.own.id, {row["id"] for row in gone.data["desk"]["new_orders"]})
        Assignment.objects.filter(pk=goods.data["id"]).update(sent_at=timezone.now() - timedelta(minutes=30))
        quiet = admin.get("/api/logistics/")
        self.assertEqual(quiet.status_code, 200)
        self.assertFalse(Notification.objects.filter(user=self.admin, text__contains="не подтвердил").exists())
        setting = AutomationSetting.objects.get(code="contractor_accept_minutes")
        self.assertIsNone(setting.minutes)
        setting.minutes = 10
        setting.save(update_fields=["minutes"])
        reminded = admin.get("/api/logistics/")
        self.assertEqual(reminded.status_code, 200)
        notes = Notification.objects.filter(user=self.admin, text__contains="не подтвердил")
        self.assertEqual(notes.count(), 1)
        self.assertIn(self.own.number, notes.first().text)
        admin.get("/api/logistics/")
        self.assertEqual(Notification.objects.filter(user=self.admin, text__contains="не подтвердил").count(), 1)
        stage = Order.objects.get(pk=self.own.id).stage
        accepted = admin.post(
            f"/api/orders/{self.own.id}/contractor/",
            {"kind": "goods", "decision": "accepted"},
            format="json",
        )
        self.assertEqual(accepted.status_code, 200, accepted.data)
        self.assertEqual(accepted.data["accept_state"], "accepted")
        self.own.refresh_from_db()
        self.assertEqual(self.own.stage, stage)
        refused = admin.post(
            f"/api/orders/{self.own.id}/contractor/",
            {"kind": "transport", "decision": "refused"},
            format="json",
        )
        self.assertEqual(refused.status_code, 200, refused.data)
        self.assertEqual(refused.data["contractor"]["name"], "ТЕСТ Транспортная компания 2")
        self.assertEqual(refused.data["accept_state"], "pending")
        self.assertEqual(Assignment.objects.filter(order=self.own, kind=Assignment.Kind.TRANSPORT).count(), 1)
        self.assertTrue(Notification.objects.filter(user=self.admin, text__contains="передано в ТК 2").exists())
        second = admin.post(
            f"/api/orders/{self.own.id}/contractor/",
            {"kind": "transport", "decision": "refused"},
            format="json",
        )
        self.assertEqual(second.status_code, 200, second.data)
        self.assertEqual(second.data["accept_state"], "refused")
        self.assertEqual(second.data["contractor"]["name"], "ТЕСТ Транспортная компания 2")
        self.assertEqual(
            self.as_user(self.agent).post(
                f"/api/orders/{self.own.id}/contractor/",
                {"kind": "goods", "decision": "accepted"},
                format="json",
            ).status_code,
            403,
        )

    def test_director_reads_calls_logistics_and_distribution(self):
        director = self.as_user(self.director)
        self.assertEqual(director.get("/api/calls/").status_code, 200)
        self.assertEqual(director.get("/api/logistics/").status_code, 200)
        self.assertEqual(director.get("/api/distribution/").status_code, 200)
        self.assertEqual(
            director.post("/api/calls/", {"direction": "incoming", "phone": "+7 000 111-00-09"}, format="json").status_code,
            403,
        )
        self.assertEqual(self.as_user(self.dispatcher).get("/api/logistics/").status_code, 403)
        self.assertEqual(self.as_user(self.agent).get("/api/calls/").status_code, 403)

    def test_order_card_moves_between_roles(self):
        from .models import Place

        dispatcher = self.as_user(self.dispatcher)
        agent = self.as_user(self.agent)
        other = self.as_user(self.other)
        admin = self.as_user(self.admin)
        director = self.as_user(self.director)
        appeal = dispatcher.post(
            "/api/appeals/",
            {
                "phone": "+7 000 640-00-01",
                "person_name": "ТЕСТ Заказчик цепочки",
                "summary": "ТЕСТ. Цепочка карточки",
                "is_test": True,
            },
            format="json",
        )
        self.assertEqual(appeal.status_code, 201, appeal.data)
        assigned = dispatcher.patch(
            f"/api/appeals/{appeal.data['id']}/",
            {"agent_id": self.agent.id},
            format="json",
        )
        self.assertEqual(assigned.status_code, 200, assigned.data)
        self.assertIsNone(assigned.data["accepted_at"])
        made = dispatcher.post(
            f"/api/appeals/{appeal.data['id']}/create-order/",
            {"contact_mode": "new"},
            format="json",
        )
        self.assertEqual(made.status_code, 201, made.data)
        order_id = made.data["id"]
        self.assertEqual(made.data["stage"], Order.Stage.HANDED_TO_AGENT)
        self.assertIn("640", made.data["customer_phone"])
        hidden = agent.get(f"/api/orders/{order_id}/")
        self.assertEqual(hidden.status_code, 200, hidden.data)
        self.assertEqual(hidden.data["stage"], Order.Stage.HANDED_TO_AGENT)
        self.assertEqual(hidden.data["customer_phone"], "")
        self.assertTrue(hidden.data["phone_hidden"])
        self.assertTrue(hidden.data["access"]["take_appeal"])
        self.assertEqual(other.get(f"/api/orders/{order_id}/").status_code, 404)
        self.assertEqual(admin.get(f"/api/orders/{order_id}/").status_code, 404)
        self.assertEqual(director.post(f"/api/orders/{order_id}/take/", {}, format="json").status_code, 403)
        called = agent.post(f"/api/orders/{order_id}/will-call/", {}, format="json")
        self.assertEqual(called.status_code, 200, called.data)
        self.assertEqual(called.data["customer_phone"], "")
        taken = agent.post(f"/api/orders/{order_id}/take/", {}, format="json")
        self.assertEqual(taken.status_code, 200, taken.data)
        self.assertEqual(taken.data["stage"], Order.Stage.IN_WORK)
        self.assertEqual(taken.data["stage_label"], "В работе")
        self.assertFalse(taken.data["access"]["take_appeal"])
        self.assertTrue(taken.data["phone_hidden"])
        change = agent.post(
            f"/api/orders/{order_id}/change-request/",
            {"text": "ТЕСТ. Уточнить время"},
            format="json",
        )
        self.assertEqual(change.status_code, 201, change.data)
        seen = director.get(f"/api/orders/{order_id}/")
        self.assertEqual(seen.status_code, 200, seen.data)
        self.assertTrue(any(item["text"] == "ТЕСТ. Уточнить время" for item in seen.data["change_requests"]))
        self.assertEqual(admin.get(f"/api/orders/{order_id}/").status_code, 200)
        line = admin.post(
            f"/api/orders/{order_id}/lines/",
            {"name": "ТЕСТ Венок", "quantity": "1", "price": "100.00"},
            format="json",
        )
        self.assertEqual(line.status_code, 201, line.data)
        admin.post(
            f"/api/orders/{order_id}/lines/",
            {"name": "ТЕСТ Катафалк", "quantity": "1", "price": "50.00"},
            format="json",
        )
        paid = agent.post(
            f"/api/orders/{order_id}/payments/",
            {
                "amount": "40.00",
                "paid_on": "2026-11-03",
                "method": "cash",
                "confirmation_file": SimpleUploadedFile("receipt.txt", b"cash"),
            },
        )
        self.assertEqual(paid.status_code, 201, paid.data)
        card = agent.get(f"/api/orders/{order_id}/")
        self.assertEqual(card.data["stage"], Order.Stage.PAID)
        self.assertEqual(card.data["stage_label"], "Оплачен частично")
        morgue = Place.objects.create(name="ТЕСТ Морг цепочки", address="ТЕСТ морг", is_morgue=True, is_test=True)
        place = Place.objects.create(name="ТЕСТ Прощание", address="ТЕСТ кладбище", is_test=True)
        filled = admin.patch(
            f"/api/orders/{order_id}/",
            {
                "morgue_id": morgue.id,
                "planned_place_id": place.id,
                "belongings_delivery_at": "2026-11-04T09:00:00+03:00",
                "farewell_departure_at": "2026-11-04T13:00:00+03:00",
            },
            format="json",
        )
        self.assertEqual(filled.status_code, 200, filled.data)
        goods = admin.post(f"/api/orders/{order_id}/handoff/", {"target": "favorit"}, format="json")
        self.assertEqual(goods.status_code, 200, goods.data)
        self.assertEqual(agent.get(f"/api/orders/{order_id}/").data["stage"], Order.Stage.HANDED_TO_CONTRACTORS)
        transport = admin.post(
            f"/api/orders/{order_id}/handoff/",
            {"target": "transport", "contractor_code": "transport_1"},
            format="json",
        )
        self.assertEqual(transport.status_code, 200, transport.data)
        self.assertEqual(
            admin.post(f"/api/orders/{order_id}/milestone/", {"status": "goods_delivered"}, format="json").status_code,
            200,
        )
        self.assertEqual(
            admin.post(
                f"/api/orders/{order_id}/milestone/",
                {"status": "transport_assigned"},
                format="json",
            ).status_code,
            200,
        )
        supplied = agent.get(f"/api/orders/{order_id}/")
        self.assertEqual(supplied.data["stage"], Order.Stage.SUPPLIED)
        self.assertFalse(supplied.data["access"]["close_order"])
        self.assertEqual(agent.post(f"/api/orders/{order_id}/close/", {}, format="json").status_code, 403)
        closed = director.post(f"/api/orders/{order_id}/close/", {}, format="json")
        self.assertEqual(closed.status_code, 200, closed.data)
        self.assertEqual(closed.data["stage"], Order.Stage.COMPLETED)
        self.assertEqual(closed.data["stage_label"], "Выполнен")
        self.assertEqual(agent.get(f"/api/orders/{order_id}/").status_code, 403)

        fresh = dispatcher.post(
            "/api/orders/",
            {
                "new_customer_name": "ТЕСТ Без обращения",
                "new_customer_phone": "+7 000 640-00-02",
                "is_test": True,
            },
            format="json",
        )
        self.assertEqual(fresh.status_code, 201, fresh.data)
        self.assertEqual(fresh.data["stage"], Order.Stage.CREATED)
        handed = dispatcher.patch(
            f"/api/orders/{fresh.data['id']}/",
            {"agent_id": self.agent.id},
            format="json",
        )
        self.assertEqual(handed.status_code, 200, handed.data)
        self.assertEqual(handed.data["stage"], Order.Stage.HANDED_TO_AGENT)
        self.assertEqual(handed.data["origin_kind"], "company")
        self.assertIn("640", handed.data["customer_phone"])
        moved = dispatcher.patch(
            f"/api/orders/{fresh.data['id']}/",
            {"agent_id": self.other.id},
            format="json",
        )
        self.assertEqual(moved.status_code, 200, moved.data)
        self.assertEqual(moved.data["stage"], Order.Stage.HANDED_TO_AGENT)
        self.assertEqual(agent.get(f"/api/orders/{fresh.data['id']}/").status_code, 404)
        waiting = other.get(f"/api/orders/{fresh.data['id']}/")
        self.assertTrue(waiting.data["access"]["take_appeal"])
        self.assertEqual(waiting.data["customer_phone"], "")
        accepted = other.post(f"/api/orders/{fresh.data['id']}/take/", {}, format="json")
        self.assertEqual(accepted.status_code, 200, accepted.data)
        self.assertEqual(accepted.data["stage"], Order.Stage.IN_WORK)
        ask = other.post(
            f"/api/orders/{fresh.data['id']}/cancellation-request/",
            {"reason": "ТЕСТ. Ошибочная карточка"},
            format="json",
        )
        self.assertEqual(ask.status_code, 200, ask.data)
        self.assertEqual(ask.data["stage"], Order.Stage.IN_WORK)
        rejected = director.post(
            f"/api/orders/{fresh.data['id']}/cancellation-request/reject/",
            {"note": "ТЕСТ. Продолжаем"},
            format="json",
        )
        self.assertEqual(rejected.status_code, 200, rejected.data)
        self.assertEqual(rejected.data["cancellation_state"], "rejected")
        self.assertEqual(rejected.data["stage"], Order.Stage.IN_WORK)
        again = other.post(
            f"/api/orders/{fresh.data['id']}/cancellation-request/",
            {"reason": "ТЕСТ. Всё же отмена"},
            format="json",
        )
        self.assertEqual(again.status_code, 200, again.data)
        annulled = director.post(f"/api/orders/{fresh.data['id']}/annul/", {}, format="json")
        self.assertEqual(annulled.status_code, 200, annulled.data)
        self.assertEqual(annulled.data["stage"], Order.Stage.CANCELLED)
        self.assertEqual(other.delete(f"/api/orders/{fresh.data['id']}/").status_code, 403)

        own = agent.post(
            "/api/orders/",
            {
                "new_customer_name": "ТЕСТ Свой заказчик",
                "new_customer_phone": "+7 000 640-00-03",
                "comment": "ТЕСТ. Заказ от агента",
                "is_test": True,
            },
            format="json",
        )
        self.assertEqual(own.status_code, 201, own.data)
        self.assertEqual(own.data["stage"], Order.Stage.IN_WORK)
        self.assertEqual(own.data["agent"]["id"], self.agent.id)
        self.assertEqual(own.data["attracted_by"]["id"], self.agent.id)
        self.assertIn("640", own.data["customer_phone"])
        self.assertFalse(own.data["phone_hidden"])
        self.assertFalse(own.data["access"]["take_appeal"])
        lead = director.get(f"/api/appeals/{own.data['appeal']['id']}/")
        self.assertEqual(lead.status_code, 200, lead.data)
        self.assertEqual(lead.data["source"]["name"], "Агент")
        self.assertEqual(lead.data["attracted_by"]["id"], self.agent.id)
        self.assertIn("640", lead.data["phone"])
        self.assertEqual(admin.get(f"/api/orders/{own.data['id']}/").status_code, 200)
        self.assertEqual(admin.get(f"/api/appeals/{own.data['appeal']['id']}/").status_code, 404)
        desk = admin.get("/api/logistics/")
        self.assertIn(own.data["id"], {row["id"] for row in desk.data["desk"]["new_orders"]})

    def test_only_dispatcher_and_director_reassign_the_agent(self):
        agent = self.as_user(self.agent)
        dropped = agent.patch(f"/api/orders/{self.own.id}/", {"agent_id": None}, format="json")
        self.assertEqual(dropped.status_code, 403)
        self.assertIn("не снимает", dropped.data["detail"])
        self.own.refresh_from_db()
        self.assertEqual(self.own.agent_id, self.agent.id)
        passed = agent.patch(f"/api/orders/{self.own.id}/", {"agent_id": self.other.id}, format="json")
        self.assertEqual(passed.status_code, 403)
        self.own.refresh_from_db()
        self.assertEqual(self.own.agent_id, self.agent.id)
        logistician = self.as_user(self.admin)
        blocked = logistician.patch(f"/api/orders/{self.own.id}/", {"agent_id": self.other.id}, format="json")
        self.assertEqual(blocked.status_code, 403)
        self.assertIn("диспетчер или директор", blocked.data["detail"])
        created = logistician.post(
            "/api/orders/",
            {"new_customer_name": "ТЕСТ Без агента логиста", "agent_id": self.agent.id, "is_test": True},
            format="json",
        )
        self.assertEqual(created.status_code, 403)
        director = self.as_user(self.director)
        moved = director.patch(f"/api/orders/{self.own.id}/", {"agent_id": self.other.id}, format="json")
        self.assertEqual(moved.status_code, 200, moved.data)
        self.assertEqual(moved.data["agent"]["id"], self.other.id)
        self.assertTrue(moved.data["phone_withheld"])
        comment = director.patch(f"/api/orders/{self.own.id}/", {"comment": "ТЕСТ. Директор правит карточку"}, format="json")
        self.assertEqual(comment.status_code, 200, comment.data)
        self.assertEqual(comment.data["comment"], "ТЕСТ. Директор правит карточку")
        blocked_stage = director.patch(f"/api/orders/{self.own.id}/", {"stage": "completed"}, format="json")
        self.assertEqual(blocked_stage.status_code, 403)
        self.assertIn("Заказ выполнен", blocked_stage.data["detail"])
        dispatcher = self.as_user(self.dispatcher)
        back = dispatcher.patch(f"/api/orders/{self.own.id}/", {"agent_id": self.agent.id}, format="json")
        self.assertEqual(back.status_code, 200, back.data)
        self.assertEqual(back.data["agent"]["id"], self.agent.id)
        self.assertEqual(back.data["stage"], Order.Stage.HANDED_TO_AGENT)

    def crematorium_from_supplier_text(self, text):
        import re

        lowered = text.lower().replace("ё", "е")
        for match in re.finditer(r"не\s+подходит|подходит", lowered):
            window = lowered[match.start() : match.start() + 120]
            if "кремат" in window or "кремац" in window:
                return not match.group(0).startswith("не")
        return None

    def test_agent_catalog_sections_and_closed_card(self):
        from .models import CatalogSection

        names = [
            "Гробы",
            "Кресты на могилу",
            "Урны для праха",
            "Венки ритуальные",
            "Аксессуары и фоторамки",
            "Венки из живых цветов",
            "Одежда ритуальная",
            "Текстиль в гроб",
            "Фурнитура",
        ]
        self.assertEqual(list(CatalogSection.objects.order_by("sort_order", "id").values_list("name", flat=True)), names)
        agent = self.as_user(self.agent)
        full = agent.get("/api/directories/sections/")
        self.assertEqual(full.status_code, 200, full.data)
        self.assertEqual(full.data["count"], 9)
        full_wreaths = next(row for row in full.data["results"] if row["name"] == "Венки ритуальные")
        self.assertEqual(
            [row["name"] for row in full_wreaths["groups"]],
            ["Венки Элит", "Венки Стандарт", "Венки Виктория", "Венки Авторские", "Венки Эконом", "Венки Заказ", "Букеты"],
        )
        full_live_flowers = next(row for row in full.data["results"] if row["name"] == "Венки из живых цветов")
        self.assertEqual(
            [row["name"] for row in full_live_flowers["groups"]],
            ["Композиции из живых цветов", "Венки из живых цветов", "Корзины", "Гирлянды"],
        )
        accessory_groups = [
            "Таблички",
            "Ленты",
            "Изделия из мрамора",
            "Аксессуары",
            "Фоторамки",
            "Прочее",
        ]
        full_accessories = next(row for row in full.data["results"] if row["name"] == "Аксессуары и фоторамки")
        self.assertEqual([row["name"] for row in full_accessories["groups"]], accessory_groups)
        clothing_groups = ["Мужская одежда", "Женская одежда", "Тапочки"]
        full_clothing = next(row for row in full.data["results"] if row["name"] == "Одежда ритуальная")
        self.assertEqual([row["name"] for row in full_clothing["groups"]], clothing_groups)
        sections = agent.get("/api/directories/sections/?filled=1")
        self.assertEqual(sections.status_code, 200, sections.data)
        shown = [row["name"] for row in sections.data["results"]]
        self.assertEqual(shown, names)
        empty = {row["name"]: row["groups"] for row in sections.data["results"]}
        self.assertEqual(empty["Фурнитура"], [])
        self.assertEqual(
            [row["name"] for row in empty["Венки из живых цветов"]],
            ["Композиции из живых цветов", "Венки из живых цветов", "Корзины", "Гирлянды"],
        )
        self.assertEqual([row["name"] for row in empty["Аксессуары и фоторамки"]], accessory_groups)
        self.assertEqual([row["name"] for row in empty["Одежда ритуальная"]], clothing_groups)
        wreaths = next(row for row in sections.data["results"] if row["name"] == "Венки ритуальные")
        self.assertEqual(
            [row["name"] for row in wreaths["groups"]],
            ["Венки Элит", "Венки Стандарт", "Венки Виктория", "Венки Авторские", "Венки Эконом", "Венки Заказ", "Букеты"],
        )
        coffins = next(row for row in sections.data["results"] if row["name"] == "Гробы")
        self.assertEqual(
            [row["name"] for row in coffins["groups"]],
            [
                "Гробы обитые тканью",
                "Гробы лакированные стандартные",
                "Гробы лакированные колоды (полуторные)",
                "Гробы лакированные спецколоды (двойные)",
                "Гробы двухкрышечные",
                "Гробы цинковые",
            ],
        )
        from .models import Product

        bouquet = Product.objects.get(sku="БУ-15")
        self.assertEqual(bouquet.section.name, "Венки ритуальные")
        self.assertEqual(bouquet.group.name, "Букеты")
        cross = Product.objects.get(sku="ПР-047")
        silver = self.checkout_with_line(agent, {"product_id": cross.id, "color": "Белый (Серебро)", "price": "1.00"})
        self.assertEqual(silver.status_code, 201, silver.data)
        self.assertEqual(silver.data["lines"][0]["name"], 'Набор для погребения габардин "Крест" (Белый (Серебро))')
        self.assertEqual(silver.data["lines"][0]["price"], "3500.00")
        self.assertEqual(self.checkout_with_line(agent, {"product_id": cross.id}).status_code, 400)
        dress = Product.objects.get(sku="о-004")
        beige = self.checkout_with_line(agent, {"product_id": dress.id, "color": "Бежевый", "price": "1.00"})
        self.assertEqual(beige.status_code, 201, beige.data)
        self.assertEqual(beige.data["lines"][0]["name"], "Комплект Символического одеяния женский для погребения (Бежевый)")
        self.assertEqual(beige.data["lines"][0]["price"], "5500.00")
        self.assertEqual(self.checkout_with_line(agent, {"product_id": dress.id}).status_code, 400)
        figured = Product.objects.get(sku="КДС-17")
        light = self.checkout_with_line(agent, {"product_id": figured.id, "color": "Светлый", "price": "1.00"})
        self.assertEqual(light.status_code, 201, light.data)
        self.assertEqual(light.data["lines"][0]["name"], 'Крест на могилу сосновый фигурный с орнаментом (Светлый)')
        self.assertEqual(light.data["lines"][0]["price"], "8950.00")
        self.assertEqual(self.checkout_with_line(agent, {"product_id": figured.id}).status_code, 400)
        lacquer = Product.objects.get(sku="УРД-4/4Л")
        dark = self.checkout_with_line(agent, {"product_id": lacquer.id, "color": "Темный", "price": "1.00"})
        self.assertEqual(dark.status_code, 201, dark.data)
        self.assertEqual(dark.data["lines"][0]["name"], "Урна для праха деревянная 4/4 Лак (Темный)")
        self.assertEqual(dark.data["lines"][0]["price"], "8500.00")
        self.assertEqual(self.checkout_with_line(agent, {"product_id": lacquer.id}).status_code, 400)
        self.assertEqual(agent.post(f"/api/orders/{self.own.id}/lines/", {"product_id": cross.id}, format="json").status_code, 403)
        self.own.stage = Order.Stage.COMPLETED
        self.own.save(update_fields=["stage"])
        self.assertEqual(agent.get(f"/api/orders/{self.own.id}/").status_code, 403)
        listed = agent.get("/api/orders/")
        self.assertIn(self.own.id, {row["id"] for row in listed.data["results"]})
        from .models import Product

        textile = Product.objects.get(sku="ПР-104")
        self.assertEqual(textile.section.name, "Текстиль в гроб")
        self.assertEqual(textile.group.name, "Комплекты")
        self.assertEqual(textile.name, "Набор атласный с узким серебряным кружевом")
        self.assertEqual(str(textile.default_price), "2200.00")
        self.assertFalse(textile.is_hidden)
        visible = Product.objects.filter(section__name="Текстиль в гроб", is_hidden=False)
        self.assertEqual(visible.count(), 58)
        batiste = Product.objects.get(sku="ПР-005")
        self.assertEqual(batiste.name, 'Набор для погребения "Батист" с вышивкой и атласной лентой')
        self.assertEqual(str(batiste.default_price), "8500.00")
        self.assertEqual(batiste.group.name, "Комплекты")
        self.assertFalse(batiste.is_hidden)
        self.assertEqual(batiste.image, "/catalog/tekstil-v-grob/pr-005.jpg")
        self.assertEqual(
            set(visible.values_list("group__name", flat=True)),
            {"Комплекты", "Подушки", "Покрывала", "Постель"},
        )
        cross = Product.objects.get(sku="ПР-047")
        self.assertEqual(cross.options["colors"], ["Белый (Серебро)", "Золотой"])
        clothing = Product.objects.get(sku="о-021")
        self.assertEqual(clothing.section.name, "Одежда ритуальная")
        self.assertFalse(clothing.is_hidden)
        dress = Product.objects.get(sku="о-004")
        self.assertEqual(dress.options["colors"], [
            "Бежевый",
            "Бордо",
            "Зелёный",
            "Коричневый",
            "Розовый",
            "Светло-зеленый",
            "Синий",
            "Сиреневый",
            "Темно-зеленый",
            "Фиолетовый",
        ])
        self.assertEqual(str(dress.default_price), "5500.00")
        visible = Product.objects.filter(section__name="Одежда ритуальная", is_hidden=False)
        self.assertEqual(visible.count(), 28)
        self.assertEqual(
            {
                name: visible.filter(group__name=name).count()
                for name in clothing_groups
            },
            {"Мужская одежда": 11, "Женская одежда": 14, "Тапочки": 3},
        )
        self.assertFalse(visible.filter(group__isnull=True).exists())
        self.assertEqual(Product.objects.get(sku="о-018").group.name, "Тапочки")
        self.assertEqual(Product.objects.get(sku="о-004").group.name, "Женская одежда")
        self.assertEqual(Product.objects.get(sku="О-006").group.name, "Мужская одежда")
        hidden_cross = Product.objects.get(sku="КДС-02")
        self.assertFalse(hidden_cross.is_hidden)
        grave = Product.objects.get(sku="КДС-17")
        self.assertEqual(grave.section.name, "Кресты на могилу")
        self.assertEqual(grave.group.name, "Сосновые кресты")
        self.assertEqual(grave.options["colors"], ["Светлый", "Темный"])
        self.assertEqual(str(grave.default_price), "8950.00")
        crosses = Product.objects.filter(section__name="Кресты на могилу", is_hidden=False)
        self.assertEqual(crosses.count(), 50)
        self.assertEqual(
            set(crosses.values_list("group__name", flat=True)),
            {
                "Сосновые кресты",
                "Металлические кресты",
                "Дубовые кресты",
                "Мусульманские столбики",
                "Бюджетные кресты",
            },
        )
        self.assertEqual(Product.objects.get(sku="КМ-010").group.name, "Металлические кресты")
        self.assertEqual(str(Product.objects.get(sku="КМ-010").default_price), "3500.00")
        self.assertIn("Высота - 190 см", Product.objects.get(sku="КМ-010").options["description"])
        hidden_urn = Product.objects.get(sku="ТР-01")
        self.assertEqual(hidden_urn.section.name, "Урны для праха")
        self.assertFalse(hidden_urn.is_hidden)
        lacquer = Product.objects.get(sku="УРД-4/4Л")
        self.assertEqual(lacquer.options["colors"], ["Светлый", "Темный"])
        self.assertEqual(str(lacquer.default_price), "8500.00")
        wood = Product.objects.get(sku="УРД-2/6Л")
        self.assertEqual(wood.options["colors"], ["Светлый", "Серебро", "Темный"])
        urns = Product.objects.filter(section__name="Урны для праха", is_hidden=False)
        self.assertEqual(urns.count(), 27)
        self.assertTrue(Product.objects.get(sku="УП-1").is_hidden)
        self.assertEqual(Product.objects.get(sku="УП-1").group.name, "Пластик")
        self.assertEqual(
            {name: urns.filter(group__name=name).count() for name in ("Пластик", "Дерево", "Керамика", "Прочее")},
            {"Пластик": 3, "Дерево": 9, "Керамика": 11, "Прочее": 4},
        )
        self.assertEqual(Product.objects.get(sku="УПБ-007").group.name, "Пластик")
        self.assertEqual(Product.objects.get(sku="УРД-4/4Л").group.name, "Дерево")
        self.assertEqual(Product.objects.get(sku="МО-БФ").group.name, "Дерево")
        self.assertEqual(Product.objects.get(sku="УКР-1").group.name, "Керамика")
        self.assertEqual(Product.objects.get(sku="ТР-01").group.name, "Прочее")
        hidden_plaque = Product.objects.get(sku="ТМК-01")
        self.assertFalse(hidden_plaque.is_hidden)
        plaque = Product.objects.get(sku="K1-2ч")
        self.assertEqual(plaque.section.name, "Аксессуары и фоторамки")
        self.assertEqual(plaque.group.name, "Таблички")
        self.assertEqual(plaque.name, "Комплект №1 черный (А4, 30*21 см)")
        self.assertEqual(str(plaque.default_price), "8200.00")
        plaques = Product.objects.filter(section__name="Аксессуары и фоторамки", is_hidden=False)
        self.assertEqual(plaques.count(), 82)
        self.assertEqual(
            {
                name: plaques.filter(group__name=name).count()
                for name in accessory_groups
            },
            {
                "Таблички": 24,
                "Ленты": 2,
                "Изделия из мрамора": 38,
                "Аксессуары": 13,
                "Фоторамки": 3,
                "Прочее": 2,
            },
        )
        self.assertEqual(Product.objects.get(sku="ФПР-А4").group.name, "Фоторамки")
        self.assertEqual(Product.objects.get(name="Дополнительная ретушь фото").group.name, "Прочее")
        self.assertEqual(Product.objects.get(sku="Б-1").group.name, "Прочее")
        self.assertEqual(Product.objects.get(sku="ВП-001").group.name, "Аксессуары")
        from decimal import Decimal

        from rest_framework.exceptions import ValidationError

        from .services import catalog_line_price

        wreaths = Product.objects.filter(group__name="Венки Элит", is_hidden=False)
        self.assertEqual(wreaths.count(), 23)
        self.assertEqual(set(wreaths.values_list("group__name", flat=True)), {"Венки Элит"})
        plain = Product.objects.get(sku="Виэ-01")
        self.assertEqual(plain.name, 'Венок "Элит" № 1')
        self.assertEqual(str(plain.default_price), "8500.00")
        self.assertEqual(plain.options, {})
        self.assertTrue(Product.objects.get(sku="Виэ-б/н").is_hidden)
        self.assertFalse(Product.objects.get(sku="Виэ-12").is_hidden)
        tall = Product.objects.get(sku="Виэ-02")
        self.assertEqual(
            tall.options["heights"],
            [{"name": "110", "price": "8500.00"}, {"name": "140", "price": "10500.00"}],
        )
        label, _unit, price = catalog_line_price(tall, {"height": "140"})
        self.assertEqual(price, Decimal("10500.00"))
        self.assertIn("140", label)
        with self.assertRaises(ValidationError):
            catalog_line_price(tall, {})
        wide = Product.objects.get(sku="Виэ-23")
        self.assertEqual([row["name"] for row in wide.options["heights"]], ["110", "120"])
        standard = Product.objects.filter(group__name="Венки Стандарт", is_hidden=False)
        self.assertEqual(standard.count(), 16)
        self.assertEqual(Product.objects.get(sku="Вис-16").name, 'Венок "Стандарт" №16')
        self.assertEqual(set(standard.values_list("section__name", flat=True)), {"Венки ритуальные"})
        self.assertFalse(Product.objects.get(sku="Вис-01").is_hidden)
        usual = Product.objects.get(sku="Вис-06")
        self.assertEqual(usual.name, 'Венок "Стандарт" № 6')
        self.assertEqual(str(usual.default_price), "3500.00")
        self.assertEqual(
            usual.options["heights"],
            [{"name": "110", "price": "3500.00"}, {"name": "90", "price": "2500.00"}],
        )
        short_label, _unit, short_price = catalog_line_price(usual, {"height": "90"})
        self.assertEqual(short_price, Decimal("2500.00"))
        self.assertIn("90", short_label)
        v_class = Product.objects.get(name='Венок «Скоба Ель» 90 × 130 см')
        self.assertEqual(v_class.section.name, "Венки ритуальные")
        self.assertEqual(v_class.group.name, "Венки Виктория")
        self.assertEqual(v_class.sku, "")
        self.assertEqual(v_class.image, "/catalog/venki/v-class-skoba-el-90x130.jpg")
        self.assertEqual(str(v_class.default_price), "13000.00")
        self.assertFalse(v_class.is_hidden)
        director_catalog = self.as_user(self.director).get("/api/catalog/products/", {"q": "Скоба Ель"})
        self.assertEqual(director_catalog.status_code, 200, director_catalog.data)
        self.assertEqual(director_catalog.data["count"], 1)
        self.assertEqual(director_catalog.data["results"][0]["group_name"], "Венки Виктория")
        self.assertEqual(director_catalog.data["results"][0]["image"], v_class.image)
        self.assertEqual(director_catalog.data["results"][0]["default_price"], "13000.00")
        president = Product.objects.get(name="Венок «Президентский Ель»")
        self.assertEqual(president.group.name, "Венки Виктория")
        self.assertEqual(president.image, "/catalog/venki/v-class-prezidentskiy-el.jpg")
        self.assertEqual(
            president.options["heights"],
            [
                {"name": "130 см", "price": "13000.00"},
                {"name": "90 см", "price": "10000.00"},
            ],
        )
        small = self.checkout_with_line(agent, {"product_id": president.id, "height": "90 см", "price": "1.00"})
        self.assertEqual(small.status_code, 201, small.data)
        self.assertEqual(small.data["lines"][0]["price"], "10000.00")
        self.assertIn("90 см", small.data["lines"][0]["name"])
        tall_v = self.checkout_with_line(agent, {"product_id": president.id, "height": "130 см", "price": "1.00"})
        self.assertEqual(tall_v.status_code, 201, tall_v.data)
        self.assertEqual(tall_v.data["lines"][0]["price"], "13000.00")
        self.assertEqual(self.checkout_with_line(agent, {"product_id": president.id}).status_code, 400)
        self.assertEqual(str(Product.objects.get(name="Венок «Сердце Ель классическое» 70 см").default_price), "8500.00")
        self.assertEqual(str(Product.objects.get(name="Флоретка «София» 75 см").default_price), "5500.00")
        self.assertEqual(str(Product.objects.get(name="Венок «Евро Ель мини» 50 см").default_price), "3500.00")
        self.assertEqual(str(Product.objects.get(name="Корзина «София» большая").default_price), "9000.00")
        self.assertEqual(Product.objects.filter(group__name="Венки Виктория", is_hidden=False).count(), 9)
        author_wreaths = Product.objects.filter(group__name="Венки Авторские", is_hidden=False)
        self.assertEqual(author_wreaths.count(), 15)
        self.assertEqual(
            set(author_wreaths.values_list("sku", flat=True)),
            {
                "ВИА-03",
                "ВИА-04",
                "ВИА-05",
                "ВИА-06",
                "ВИА-07",
                "ВИА-08",
                "ВИА-09",
                "ВИА-10",
                "ВИА-12",
                "ВИА-13",
                "ВИА-14",
                "ВИА-15",
                "ВИА-16",
                "ВИА-18",
                "ВИА-19",
            },
        )
        self.assertEqual(
            set(author_wreaths.values_list("default_price", flat=True)),
            {Decimal("11500.00"), Decimal("13500.00")},
        )
        author_seven = author_wreaths.get(sku="ВИА-07")
        self.assertEqual(author_seven.name, 'Венок "Авторский" №7')
        self.assertEqual(str(author_seven.default_price), "11500.00")
        self.assertEqual(author_seven.image, "/catalog/venki-avtorskie/via-07.webp")
        live_flowers = Product.objects.filter(group__name="Композиции из живых цветов", is_hidden=False)
        self.assertEqual(live_flowers.count(), 24)
        self.assertEqual(
            set(live_flowers.values_list("sku", flat=True)),
            {
                "ВЖФ.1.1",
                "ВЖФ.1.2",
                "ВЖФ.1.3",
                "ВЖФ.1.5",
                "ВЖФ.1.6",
                "ВЖФ.1.9",
                "ВЖФ.1.10",
                "ВЖФ.1.11",
                "ВЖФ.1.13",
                "ВЖФ.1.14",
                "ВЖФ.2.2",
                "ВЖФ.2.5",
                "ВЖФ.2.7",
                "ВЖФ.2.10",
                "ВЖФ.2.11",
                "ВЖФ.2.14",
                "ВЖФ.2.18",
                "ВЖФ.2.19",
                "ВЖФ.2.20",
                "ВЖФ.2.21",
                "ВЖФ.2.22",
                "ВЖФЭ.1",
                "ВЖФЭ.2",
                "ВЖЕК.2",
            },
        )
        euro_wheel = live_flowers.get(sku="ВЖЕК.2")
        self.assertEqual(euro_wheel.section.name, "Венки из живых цветов")
        self.assertEqual(euro_wheel.name, 'Композиция из живых цветов "ЕвроКолесо" 60 см')
        self.assertEqual(str(euro_wheel.default_price), "30000.00")
        self.assertEqual(euro_wheel.image, "/catalog/zhivye-cvety/vzhek-2.webp")
        fresh_wreaths = Product.objects.filter(group__name="Венки из живых цветов", is_hidden=False)
        self.assertEqual(fresh_wreaths.count(), 20)
        stand = fresh_wreaths.get(sku="ПВЖ-1")
        self.assertEqual(stand.name, "Подставка под венок")
        self.assertEqual(str(stand.default_price), "4000.00")
        tricolor = fresh_wreaths.get(sku="ВЖ-20")
        self.assertEqual(tricolor.name, "Венок из живых цветов Триколор")
        self.assertEqual(str(tricolor.default_price), "44000.00")
        ribbon = Product.objects.get(sku="ЛЗ")
        self.assertEqual(ribbon.section.name, "Аксессуары и фоторамки")
        self.assertEqual(ribbon.group.name, "Ленты")
        self.assertEqual(ribbon.name, "Лента на заказ 10 см (текст «золото»)")
        self.assertEqual(str(ribbon.default_price), "1500.00")
        self.assertEqual(len(ribbon.options["inscriptions"]), 58)
        self.assertIn("Вечная память", ribbon.options["inscriptions"])
        ribbon_label, _unit, ribbon_price = catalog_line_price(ribbon, {"inscription": "Вечная память"})
        self.assertEqual(ribbon_price, Decimal("1500.00"))
        self.assertIn("Вечная память", ribbon_label)
        with self.assertRaises(ValidationError):
            catalog_line_price(ribbon, {})
        statue = Product.objects.get(sku="ЛС-160")
        self.assertEqual(statue.name, "Статуя")
        self.assertEqual(str(statue.default_price), "950000.00")
        self.assertEqual(statue.section.name, "Аксессуары и фоторамки")
        self.assertEqual(statue.group.name, "Изделия из мрамора")
        lids = Product.objects.filter(group__name="Гробы двухкрышечные", is_hidden=False)
        self.assertEqual(lids.count(), 24)
        self.assertEqual(set(lids.values_list("section__name", flat=True)), {"Гробы"})
        self.assertFalse(Product.objects.get(sku="ФЧ-2 Б").is_hidden)
        self.assertFalse(Product.objects.get(sku="Ф-8 Т/С").is_hidden)
        elegant = Product.objects.get(sku="ФЭ-2Т/С/В")
        self.assertEqual(elegant.name, 'Гроб двухкрышечный "Элегант"')
        self.assertEqual(str(elegant.default_price), "92000.00")
        self.assertEqual(elegant.options["colors"], ["Венге", "Светлый", "Темный"])
        color_label, _unit, color_price = catalog_line_price(elegant, {"color": "Венге"})
        self.assertEqual(color_price, Decimal("92000.00"))
        self.assertIn("Венге", color_label)
        vegas = Product.objects.get(sku="ФВ-2")
        self.assertIn("Не подходит для крематория", vegas.options["description"])
        self.assertIs(vegas.options["crematorium"], False)
        self.assertEqual(set(vegas.options), {"crematorium", "description"})
        self.assertEqual(str(vegas.default_price), "150000.00")
        halves = Product.objects.filter(group__name="Гробы лакированные колоды (полуторные)", is_hidden=False)
        self.assertEqual(set(halves.values_list("sku", flat=True)), {"ФТРК-6", "ФСК-4", "ФПУК-4", "ФКЛК-6 С/Т", "ФСИК-6В", "ФВРК-6", "ФБК-6 ТМ/СМ/ТГ/СГ"})
        self.assertEqual(set(halves.values_list("section__name", flat=True)), {"Гробы"})
        chest = Product.objects.get(sku="ФТРК-6")
        self.assertEqual(chest.name, 'Гроб "ТРУНА" 6 гранный колода')
        self.assertEqual(str(chest.default_price), "29000.00")
        self.assertIn("Не подходит для крематория", chest.options["description"])
        self.assertIs(chest.options["crematorium"], False)
        classic = Product.objects.get(sku="ФКЛК-6 С/Т")
        self.assertEqual(classic.options["colors"], ["Светлая", "Темная"])
        self.assertEqual(classic.options["lengths"], ["1.8", "1.9", "2.0", "2.1"])
        classic_label, _unit, classic_price = catalog_line_price(classic, {"color": "Темная", "length": "2.1"})
        self.assertEqual(classic_price, Decimal("47000.00"))
        self.assertIn("Темная", classic_label)
        self.assertIn("2.1", classic_label)
        peter = Product.objects.get(sku="ФПУК-4")
        self.assertEqual(peter.options["lengths"], ["2.0", "2.1"])
        self.assertNotIn("colors", peter.options)
        doubles = Product.objects.filter(group__name="Гробы лакированные спецколоды (двойные)", is_hidden=False)
        self.assertEqual(set(doubles.values_list("sku", flat=True)), {"ФС-СК-4"})
        self.assertEqual(set(doubles.values_list("section__name", flat=True)), {"Гробы"})
        special = Product.objects.get(sku="ФС-СК-4")
        self.assertEqual(special.name, 'Гроб "Стандарт" 4 гранный спецколода')
        self.assertEqual(str(special.default_price), "45000.00")
        self.assertEqual(special.options["lengths"], ["1.9", "2.0", "2.1"])
        self.assertNotIn("colors", special.options)
        special_label, _unit, special_price = catalog_line_price(special, {"length": "2.1"})
        self.assertEqual(special_price, Decimal("45000.00"))
        self.assertIn("2.1", special_label)
        zinc = Product.objects.filter(group__name="Гробы цинковые", is_hidden=False)
        self.assertEqual(set(zinc.values_list("sku", flat=True)), {"ЯЦД", "ЯЦТ", "ЯЦС/У", "ЯЦС", "ЯЦК (ЯЦ-004)"})
        self.assertEqual(set(zinc.values_list("section__name", flat=True)), {"Гробы"})
        child_box = Product.objects.get(sku="ЯЦД")
        self.assertEqual(child_box.name, "Ящик цинковый под гроб детский")
        self.assertEqual(str(child_box.default_price), "12000.00")
        self.assertIn("135см - длина", child_box.options["description"])
        self.assertNotIn("crematorium", child_box.options)
        self.assertNotIn("Не подходит", child_box.options["description"])
        body_box = Product.objects.get(sku="ЯЦТ")
        self.assertEqual(body_box.options["lengths"], ["1.8", "1.9", "2.0"])
        body_label, _unit, body_price = catalog_line_price(body_box, {"length": "2.0"})
        self.assertEqual(body_price, Decimal("24500.00"))
        self.assertIn("2.0", body_label)
        standard = Product.objects.filter(group__name="Гробы лакированные стандартные", is_hidden=False)
        self.assertEqual(
            set(standard.values_list("sku", flat=True)),
            {
                "ФКР-6",
                "Б-4",
                "ФЭ-6",
                "Б-6",
                "Ф-6/1",
                "ФС-4 Т",
                "ФС-6",
                "ФПУ-6",
                "Ф-4/1",
                "ФЭР-6 С/Т",
                "ФСИ-6 СГ/ТМ",
                "ФКЗ-6Д",
                "ФКЗ-6В",
                "ФСИ-6 В",
                "ФБ-6 СМ/СГ/ТМ/ТГ",
            },
        )
        self.assertEqual(set(standard.values_list("section__name", flat=True)), {"Гробы"})
        cremona = Product.objects.get(sku="ФКР-6")
        self.assertEqual(cremona.name, 'Гроб "Кремона" 6 гранный')
        self.assertEqual(str(cremona.default_price), "23000.00")
        import json
        from pathlib import Path

        supplier = json.loads(
            (Path(__file__).resolve().parent / "data" / "grs_descriptions.json").read_text(encoding="utf-8")
        )
        self.assertEqual(cremona.options["description"], supplier["ФКР-6"])
        self.assertIs(cremona.options["crematorium"], True)
        self.assertIn("Материал: Сосна", cremona.options["description"])
        dark_elegy = Product.objects.get(sku="Б-4")
        self.assertIs(dark_elegy.options["crematorium"], False)
        self.assertIn("Не подходит для крематория", dark_elegy.options["description"])
        self.assertIn("ЛДСП", dark_elegy.options["description"])
        self.assertIn("МДФ", dark_elegy.options["description"])
        wooden = Product.objects.filter(section__name="Гробы", is_hidden=False).exclude(group__name="Гробы цинковые")
        self.assertGreater(wooden.count(), 0)
        for row in wooden:
            text = row.options.get("description") or ""
            self.assertEqual(text, supplier[row.sku], row.sku)
            verdict = self.crematorium_from_supplier_text(text)
            if verdict is None:
                self.assertIs(row.options.get("crematorium"), True, row.sku)
            else:
                self.assertIs(row.options.get("crematorium"), verdict, row.sku)
        self.assertTrue(all("crematorium" not in row.options for row in zinc))
        self.assertTrue(all(row.options.get("description") == supplier[row.sku] for row in zinc))
        visible = Product.objects.filter(is_hidden=False).exclude(sku="")
        self.assertEqual(
            set(visible.exclude(sku__in=supplier).values_list("sku", flat=True)),
            {"ВИА-15", "Виэ-01", "Виэ-08", "Виэ-11", "КДЛ-120", "КДЯ-04", "КДЯ-10", "КДД-180Г"},
        )
        for row in Product.objects.filter(sku__in=supplier):
            self.assertEqual(row.options.get("description"), supplier[row.sku], row.sku)
        metal = Product.objects.get(sku="Р-005")
        plain_twist = Product.objects.get(sku="Р-003")
        self.assertEqual(metal.options.get("description"), "Закрутка на гроб металл")
        self.assertNotIn("crematorium", metal.options)
        self.assertEqual(plain_twist.options.get("description"), "Закрутка на гроб")
        retouch = Product.objects.get(name="Дополнительная ретушь фото", sku="")
        self.assertEqual(retouch.options.get("description"), "Дополнительная ретушь фото")
        cast_plate = Product.objects.get(name="Табличка на крест литая", sku="")
        self.assertEqual(cast_plate.options.get("description"), "Табличка на крест литая")
        catalog = agent.get("/api/directories/products/")
        self.assertEqual(catalog.data["count"], Product.objects.filter(is_hidden=False).count())
        self.assertEqual(len(catalog.data["results"]), catalog.data["count"])
        prices = []
        by_section = {}
        for row in catalog.data["results"]:
            price = float(row["default_price"]) if row["default_price"] is not None else -1
            prices.append(price)
            by_section.setdefault(row["section"], []).append(price)
        self.assertEqual(prices, sorted(prices, reverse=True))
        for section_id, section_prices in by_section.items():
            self.assertEqual(section_prices, sorted(section_prices, reverse=True), section_id)
        catalog_products = Product.objects.filter(section__isnull=False)
        self.assertEqual(catalog_products.filter(is_hidden=False).count(), 485)
        self.assertEqual(
            set(catalog_products.filter(is_hidden=True).values_list("sku", flat=True)),
            {"УП-1", "Виэ-б/н"},
        )
        self.assertEqual(
            set(catalog_products.filter(is_hidden=False, image="").values_list("sku", flat=True)),
            {"Р-005"},
        )
        self.assertFalse(catalog_products.exclude(image="").filter(is_hidden=True).exists())
        public = Path(settings.BASE_DIR).parent / "frontend" / "public"
        for image in catalog_products.exclude(image="").values_list("image", flat=True):
            self.assertTrue((public / image.lstrip("/")).is_file(), image)
        self.assertEqual(
            set(catalog_products.filter(is_hidden=False).values_list("section__name", flat=True)),
            {
                "Гробы",
                "Кресты на могилу",
                "Урны для праха",
                "Венки ритуальные",
                "Аксессуары и фоторамки",
                "Венки из живых цветов",
                "Одежда ритуальная",
                "Текстиль в гроб",
                "Фурнитура",
            },
        )
        self.assertEqual(
            set(Product.objects.filter(section__name="Текстиль в гроб").values_list("group__name", flat=True)),
            {"Комплекты", "Подушки", "Покрывала", "Постель"},
        )
        furniture = Product.objects.filter(section__name="Фурнитура", is_hidden=False)
        self.assertEqual(furniture.count(), 10)
        metal_twist = furniture.get(sku="Р-005")
        self.assertEqual(metal_twist.name, "Закрутка на гроб метал")
        self.assertEqual(str(metal_twist.default_price), "500.00")
        self.assertEqual(metal_twist.image, "")
        latch = furniture.get(sku="РЗ-002")
        self.assertEqual(latch.name, "Защелка для гроба металлическая")
        self.assertEqual(str(latch.default_price), "300.00")
        self.assertEqual(latch.image, "/catalog/furnitura/zaschelka.jpg")
        handle = furniture.get(name="Ручка на гроб «Металл»")
        self.assertEqual(handle.sku, "")
        self.assertEqual(str(handle.default_price), "1000.00")
        openwork = furniture.get(sku="КГ-002/1")
        self.assertEqual(openwork.name, "Крест на гроб «Ажурный №2»")
        self.assertEqual(str(openwork.default_price), "1200.00")

    def test_product_catalog_management_is_only_for_director_and_superadmin(self):
        from .models import Product

        url = "/api/catalog/products/"
        hidden = Product.objects.create(name="Скрытый тестовый товар", sku="ТЕСТ-КАТ-СКРЫТ", is_hidden=True)
        for role in (self.agent, self.dispatcher, self.admin):
            with self.subTest(role=role.username):
                client = self.as_user(role)
                self.assertEqual(client.get(url).status_code, 403)
                self.assertEqual(client.get("/api/catalog/sections/").status_code, 403)
                self.assertEqual(client.post(url, {"name": "Запрещено"}).status_code, 403)
                self.assertEqual(client.patch(f"{url}{hidden.id}/", {"name": "Запрещено"}).status_code, 403)
                self.assertEqual(client.delete(f"{url}{hidden.id}/").status_code, 403)
                self.assertEqual(client.post("/api/directories/products/", {"name": "Запрещено"}).status_code, 405)

        superadmin = self.person("catalog-superadmin", StaffRole.Code.SUPERADMIN)
        for role in (self.director, superadmin):
            client = self.as_user(role)
            response = client.get(url, {"q": hidden.sku, "visibility": "hidden", "section": "none"})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.data["count"], 1)
            row = response.data["results"][0]
            self.assertTrue(row["is_hidden"])
            self.assertIn("created_at", row)
            self.assertIn("updated_at", row)
            self.assertEqual(client.get("/api/catalog/sections/").status_code, 200)

        agent = self.as_user(self.agent)
        sales = agent.get("/api/directories/products/", {"q": hidden.sku})
        self.assertEqual(sales.data["count"], 0)
        self.assertEqual(self.checkout_with_line(agent, {"product_id": hidden.pk}).status_code, 400)

    def test_director_manages_product_fields_without_breaking_order_links(self):
        from .models import CatalogGroup, CatalogSection, OrderLine, Product

        catalog = self.as_user(self.director)
        url = "/api/catalog/products/"
        section = CatalogSection.objects.create(name="Тестовый раздел каталога")
        group = CatalogGroup.objects.create(section=section, name="Тестовая категория")
        options = {"colors": ["белый"], "sizes": [{"name": "Большой", "price": "250.00"}]}
        response = catalog.post(url, {
            "name": "Тестовый товар",
            "sku": "ТЕСТ-КАТ-НОВЫЙ",
            "unit": "шт.",
            "image": "/catalog/example.png",
            "default_price": "125.00",
            "options": options,
            "section": section.id,
            "group": group.id,
            "is_test": True,
        }, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["options"], options)
        self.assertEqual(response.data["section_name"], section.name)
        self.assertEqual(response.data["group_name"], group.name)
        self.assertEqual(response.data["image"], "/catalog/example.png")
        product_id = response.data["id"]
        detail = f"{url}{product_id}/"
        self.assertEqual(catalog.patch(detail, {"section": None}, format="json").status_code, 400)
        bad_price = {"heights": [{"name": "Малый", "price": "invalid"}]}
        self.assertEqual(catalog.patch(detail, {"options": bad_price}, format="json").status_code, 400)

        line = OrderLine.objects.create(order=self.own, product_id=product_id, name="Сохранённое название", quantity=1, price=125)
        self.assertEqual(catalog.delete(detail).status_code, 409)
        updated = catalog.patch(detail, {"name": "Новое название", "is_hidden": True}, format="json")
        self.assertEqual(updated.status_code, 200, updated.data)
        line.refresh_from_db()
        self.assertEqual(line.product_id, product_id)
        self.assertEqual(line.name, "Сохранённое название")
        self.assertTrue(Product.objects.get(pk=product_id).is_hidden)

        unused = Product.objects.create(name="Товар без заказов")
        self.assertEqual(catalog.delete(f"{url}{unused.id}/").status_code, 204)
        self.assertFalse(Product.objects.filter(pk=unused.id).exists())

    def test_agent_adds_catalog_product_to_own_order(self):
        from decimal import Decimal

        from .models import Product

        product = Product.objects.create(
            name="ТЕСТ Гроб Кремона",
            sku="ТЕСТ-ФКР",
            default_price=Decimal("23000.00"),
            is_test=True,
        )
        agent = self.as_user(self.agent)
        locked = agent.post(f"/api/orders/{self.own.id}/lines/", {"product_id": product.id}, format="json")
        self.assertEqual(locked.status_code, 403)
        blank = agent.patch(f"/api/orders/{self.own.id}/", {"client_address": "ТЕСТ. Уже в системе"}, format="json")
        self.assertEqual(blank.status_code, 403)
        self.assertIn("Оформить заказ", blank.data["detail"])
        added = self.checkout_with_line(agent, {"product_id": product.id, "price": "1.00", "name": "Другое"})
        self.assertEqual(added.status_code, 201, added.data)
        self.assertEqual(added.data["lines"][0]["name"], "ТЕСТ Гроб Кремона")
        self.assertEqual(added.data["lines"][0]["price"], "23000.00")
        self.assertEqual(added.data["lines"][0]["quantity"], "1.00")
        free = self.checkout_with_line(agent, {"name": "Своя позиция", "quantity": "1", "price": "10.00"})
        self.assertEqual(free.status_code, 400)
        self.assertEqual(
            agent.patch(
                f"/api/orders/{added.data['id']}/lines/{added.data['lines'][0]['id']}/",
                {"quantity": "2"},
                format="json",
            ).status_code,
            403,
        )
        service = self.checkout_with_line(agent, {"name": "Выезд за КАД", "quantity": "2", "price": "1.00"})
        self.assertEqual(service.status_code, 201, service.data)
        self.assertEqual(service.data["lines"][0]["name"], "Выезд за КАД")
        self.assertEqual(service.data["lines"][0]["price"], "3000.00")
        self.assertEqual(service.data["lines"][0]["quantity"], "2.00")
        kilometres = self.checkout_with_line(
            agent,
            {"name": "Перевозка транспортом за пределами КАД", "quantity": "10", "price": "1.00"},
        )
        self.assertEqual(kilometres.status_code, 201, kilometres.data)
        self.assertEqual(kilometres.data["lines"][0]["price"], "75.00")
        self.assertEqual(kilometres.data["lines"][0]["unit"], "км")
        self.assertEqual(kilometres.data["lines"][0]["quantity"], "10.00")
        self.assertEqual(kilometres.data["lines"][0]["amount"], "750.00")
        burial = self.checkout_with_line(agent, {"name": "Организация захоронения урны", "quantity": "1", "price": "1.00"})
        self.assertEqual(burial.status_code, 201, burial.data)
        self.assertEqual(burial.data["lines"][0]["price"], "5500.00")
        vip = self.checkout_with_line(agent, {"name": "Услуги по погребению. Пакет ВИП", "quantity": "1", "price": "1.00"})
        self.assertEqual(vip.status_code, 201, vip.data)
        self.assertEqual(vip.data["lines"][0]["name"], "Услуги по погребению. Пакет ВИП")
        self.assertEqual(vip.data["lines"][0]["price"], "50000.00")
        self.own.stage = Order.Stage.COMPLETED
        self.own.save(update_fields=["stage"])
        closed = agent.post(f"/api/orders/{self.own.id}/lines/", {"product_id": product.id}, format="json")
        self.assertEqual(closed.status_code, 403)

    def test_fabric_coffin_price_follows_size(self):
        from .models import Product

        product = Product.objects.get(sku="ГШ-01")
        self.assertEqual(product.name, '"Гладь" шелк')
        self.assertEqual(product.group.name, "Гробы обитые тканью")
        self.assertEqual(product.group.section.groups.filter(name="Гробы обитые тканью").count(), 1)
        self.assertFalse(product.is_hidden)
        visible = product.group.products.filter(is_hidden=False)
        self.assertEqual(visible.count(), 27)
        blank = visible.get(sku="ГБ-15")
        self.assertEqual(blank.name, 'Заготовка "Мусульманская" не обитая')
        self.assertEqual(blank.image, "/catalog/groby-obitye-tkanyu/gb-15.jpg")
        self.assertEqual(str(blank.default_price), "9200.00")
        atlas = Product.objects.get(sku="ГА-13")
        self.assertFalse(atlas.is_hidden)
        self.assertEqual(atlas.name, '"Чехол" Атлас')
        self.assertEqual(str(atlas.default_price), "14500.00")
        self.assertIn("Цвета в наличии", atlas.options["description"])
        self.assertIs(atlas.options["crematorium"], True)
        self.assertEqual(blank.options.get("description"), 'Заготовка "Мусульманская" не обитая')
        self.assertIn("Подходит в крематорий", product.options["description"])
        self.assertIn("Домовина", product.options["description"])
        self.assertIs(product.options["crematorium"], True)
        self.assertIn("Бордо", product.options["colors"])
        self.assertIn("1.90", product.options["lengths"])
        agent = self.as_user(self.agent)
        standard = self.checkout_with_line(
            agent,
            {"product_id": product.id, "color": "Бордо", "length": "1.90", "size": "Стандарт", "price": "1.00"},
        )
        self.assertEqual(standard.status_code, 201, standard.data)
        self.assertEqual(standard.data["lines"][0]["name"], '"Гладь" шелк (Бордо, 1.90, Стандарт)')
        self.assertEqual(standard.data["lines"][0]["price"], "8100.00")
        deck = self.checkout_with_line(
            agent,
            {"product_id": product.id, "color": "Белый", "length": "2.10", "size": "Колода"},
        )
        self.assertEqual(deck.status_code, 201, deck.data)
        self.assertEqual(deck.data["lines"][0]["price"], "9200.00")
        wide = self.checkout_with_line(
            agent,
            {"product_id": product.id, "color": "Черный", "length": "1.70", "size": "Спецколода"},
        )
        self.assertEqual(wide.status_code, 201, wide.data)
        self.assertEqual(wide.data["lines"][0]["price"], "11300.00")
        missing = self.checkout_with_line(agent, {"product_id": product.id})
        self.assertEqual(missing.status_code, 400)
        mourning = Product.objects.get(sku="ГА-08/1")
        self.assertIn("Изумрудный", mourning.options["colors"])
        self.assertIn("1.90", mourning.options["lengths"])
        mourning_line = self.checkout_with_line(
            agent,
            {"product_id": mourning.id, "color": "Изумрудный", "length": "2.00", "size": "Колода", "price": "1.00"},
        )
        self.assertEqual(mourning_line.status_code, 201, mourning_line.data)
        self.assertEqual(mourning_line.data["lines"][0]["name"], '"Траур" атлас №1 (Изумрудный, 2.00, Колода)')
        self.assertEqual(mourning_line.data["lines"][0]["price"], "19600.00")
        wide = self.checkout_with_line(
            agent,
            {"product_id": mourning.id, "color": "Белый", "length": "1.80", "size": "Спецколода"},
        )
        self.assertEqual(wide.status_code, 201, wide.data)
        self.assertEqual(wide.data["lines"][0]["price"], "21700.00")

    def test_agent_checkout_saves_order_and_copies_only_customer(self):
        from decimal import Decimal

        from .models import Deceased, OrderContact, Payment, Place, Product

        product = Product.objects.create(
            name="ТЕСТ Гроб оформления",
            sku="ТЕСТ-ОФ",
            default_price=Decimal("8100.00"),
            is_test=True,
        )
        morgue = Place.objects.create(name="ТЕСТ Морг оформления", is_morgue=True, is_test=True)
        contact = Contact.objects.create(full_name="ТЕСТ Заказчик повтор", phone="+7 000 111-22-33", is_test=True)
        OrderContact.objects.create(order=self.own, contact=contact, role=OrderContact.Role.CUSTOMER)
        self.own.deceased = Deceased.objects.create(full_name="ТЕСТ Усопший чужой", is_test=True)
        self.own.client_email = "repeat@example.test"
        self.own.client_address = "ТЕСТ адрес заказчика"
        self.own.comment = "ТЕСТ комментарий прошлого заказа"
        self.own.burial_method = Order.Burial.CREMATION
        self.own.save()
        agent = self.as_user(self.agent)
        copy = agent.get(f"/api/orders/{self.own.id}/customer/")
        self.assertEqual(copy.status_code, 200, copy.data)
        self.assertEqual(copy.data["customer_name"], "ТЕСТ Заказчик повтор")
        self.assertEqual(copy.data["customer_phone"], "+7 000 111-22-33")
        previous = agent.get("/api/orders/previous-customer/")
        self.assertEqual(previous.status_code, 200, previous.data)
        self.assertEqual(previous.data["id"], self.own.id)
        self.assertEqual(previous.data["customer_name"], "ТЕСТ Заказчик повтор")
        self.assertEqual(copy.data["client_email"], "repeat@example.test")
        self.assertNotIn("deceased_name", copy.data)
        self.assertNotIn("burial_method", copy.data)
        self.assertNotIn("comment", copy.data)
        self.assertEqual(agent.get(f"/api/orders/{self.foreign.id}/customer/").status_code, 404)
        self.own.stage = Order.Stage.COMPLETED
        self.own.save(update_fields=["stage"])
        self.assertEqual(agent.get(f"/api/orders/{self.own.id}/").status_code, 403)
        closed_copy = agent.get(f"/api/orders/{self.own.id}/customer/")
        self.assertEqual(closed_copy.status_code, 200, closed_copy.data)
        self.assertEqual(closed_copy.data["customer_name"], "ТЕСТ Заказчик повтор")
        blocked = self.as_user(self.dispatcher).post(
            "/api/orders/checkout/",
            {"customer_name": "ТЕСТ"},
            format="json",
        )
        self.assertEqual(blocked.status_code, 403)
        created = agent.post(
            "/api/orders/checkout/",
            {
                "customer_name": copy.data["customer_name"],
                "customer_phone": copy.data["customer_phone"],
                "client_email": copy.data["client_email"],
                "client_address": copy.data["client_address"],
                "origin_kind": "own",
                "deceased_name": "ТЕСТ Новый усопший",
                "birth_date": "1940-01-02",
                "death_date": "2026-11-01",
                "death_place": "ТЕСТ место смерти",
                "burial_method": "cargo_200",
                "morgue_id": morgue.id,
                "belongings_delivery_at": "2026-11-08",
                "farewell_departure_at": "2026-11-09",
                "route": "ТЕСТ маршрут",
                "comment": "ТЕСТ комментарий оформления",
                "pay_when": "sbp",
                "related_order_id": self.own.id,
                "lines": [
                    {"product_id": product.id, "quantity": "1", "delivery": "hearse", "price": "1.00", "name": "Подмена"},
                    {"name": "Выезд за КАД", "quantity": "1", "price": "1.00", "delivery": "pickup"},
                ],
            },
            format="json",
        )
        self.assertEqual(created.status_code, 201, created.data)
        self.assertEqual(created.data["customer_name"], "ТЕСТ Заказчик повтор")
        self.assertEqual(created.data["deceased"]["full_name"], "ТЕСТ Новый усопший")
        self.assertEqual(created.data["deceased"]["death_place"], "ТЕСТ место смерти")
        self.assertEqual(created.data["burial_method"], "cargo_200")
        self.assertEqual(created.data["burial_label"], "груз 200 - самолет")
        self.assertEqual(created.data["morgue"]["name"], "ТЕСТ Морг оформления")
        self.assertEqual(created.data["client_address"], "ТЕСТ адрес заказчика")
        self.assertEqual(created.data["route"], "ТЕСТ маршрут")
        self.assertEqual(created.data["pay_when"], "sbp")
        self.assertEqual(created.data["pay_when_label"], "СБП")
        self.assertEqual(created.data["origin_label"], "свой заказ")
        self.assertEqual(created.data["settlement_status"], Order.Settlement.OPEN)
        self.assertEqual(created.data["stage"], Order.Stage.IN_WORK)
        self.assertEqual(created.data["related_order"]["id"], self.own.id)
        self.assertEqual(len(created.data["payments"]), 0)
        self.assertEqual(Payment.objects.filter(order_id=created.data["id"]).count(), 0)
        coffin = next(row for row in created.data["lines"] if row["product"])
        self.assertEqual(coffin["name"], "ТЕСТ Гроб оформления")
        self.assertEqual(coffin["price"], "8100.00")
        self.assertEqual(coffin["delivery"], "")
        self.assertEqual(coffin["delivery_label"], "")
        service = next(row for row in created.data["lines"] if row["name"] == "Выезд за КАД")
        self.assertEqual(service["delivery"], "")
        saved = Order.objects.get(pk=created.data["id"])
        self.assertTrue(saved.appeal.is_repeat)
        self.assertEqual(saved.deceased.full_name, "ТЕСТ Новый усопший")
        self.assertNotEqual(saved.comment, "ТЕСТ комментарий прошлого заказа")
        foreign = agent.post(
            "/api/orders/checkout/",
            {"customer_name": "ТЕСТ", "related_order_id": self.foreign.id, "lines": []},
            format="json",
        )
        self.assertEqual(foreign.status_code, 400)
        unknown = agent.post(
            "/api/orders/checkout/",
            {"customer_name": "ТЕСТ", "burial_method": "нет такого"},
            format="json",
        )
        self.assertEqual(unknown.status_code, 400)
        old_pay = agent.post(
            "/api/orders/checkout/",
            {"customer_name": "ТЕСТ", "pay_when": "on_receipt", "origin_kind": "walk_in"},
            format="json",
        )
        self.assertEqual(old_pay.status_code, 400)

    def test_import_morgues_replaces_the_old_list(self):
        from io import StringIO

        from django.core.management import call_command

        from .models import Place
        from .morgue_import import morgue_rows

        rows = morgue_rows()
        names = [row["name"] for row in rows]
        self.assertEqual(len(names), 37)
        self.assertEqual(len(set(names)), 37)
        self.assertEqual(names[0], "Сантьяго де куба 7 Областная 122")
        self.assertEqual(names[-1], "ГБ 40 Сестрорецк")
        self.assertTrue(all(set(row) == {"name", "address"} for row in rows))
        old = Place.objects.create(name="Городская больница №26", address="Костюшко, 2", is_morgue=True)
        used = Place.objects.create(name="Старый морг", address="ТЕСТ старый адрес", is_morgue=True)
        self.own.morgue = used
        self.own.save(update_fields=["morgue"])
        first = StringIO()
        call_command("import_morgues", stdout=first)
        text = first.getvalue()
        self.assertIn("добавлено: 0", text)
        self.assertIn("уже были: 37", text)
        self.assertIn("убрано: 1", text)
        self.assertIn("оставлено в заказах: 1", text)
        self.assertIn("взяты только название и адрес", text)
        self.assertFalse(Place.objects.filter(pk=old.pk).exists())
        used.refresh_from_db()
        self.assertFalse(used.is_morgue)
        self.own.refresh_from_db()
        self.assertEqual(self.own.morgue_id, used.id)
        self.assertEqual(
            set(Place.objects.filter(is_morgue=True, is_test=False).values_list("name", flat=True)),
            set(names),
        )
        listed = self.as_user(self.agent).get("/api/orders/checkout/")
        self.assertEqual(listed.status_code, 200, listed.data)
        listed_names = {row["name"] for row in listed.data["morgues"]}
        self.assertTrue(set(names) <= listed_names)
        self.assertNotIn("Городская больница №26", listed_names)
        self.assertNotIn("Старый морг", listed_names)
        self.assertNotIn("Морг НИИ им. Джанелидзе", listed_names)
        match = next(row for row in listed.data["morgues"] if row["name"] == "НИИ Джанелидз")
        self.assertEqual(match["address"], "")
        self.assertEqual(set(match), {"id", "name", "address"})
        second = StringIO()
        call_command("import_morgues", stdout=second)
        self.assertIn("добавлено: 0", second.getvalue())
        self.assertIn("убрано: 0", second.getvalue())
        self.assertIn("оставлено в заказах: 0", second.getvalue())

    def test_import_catalog_folder_matches_sku(self):
        import json
        from io import StringIO
        from pathlib import Path
        import tempfile

        from django.conf import settings
        from django.core.management import call_command
        from django.core.management.base import CommandError

        from .models import Product

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "images").mkdir()
            (root / "images" / "one.jpg").write_bytes(b"\xff\xd8\xff\xd9")
            payload = {
                "subsection": "Гробы лакированные стандартные",
                "products": [
                    {
                        "sku": "ТЕСТ-ФКР",
                        "name": "ТЕСТ Гроб Кремона",
                        "price": "23000.00",
                        "currency": "RUB",
                        "image": "images/one.jpg",
                        "category": {"slug": "test-groby", "name": "Гробы лакированные стандартные"},
                    }
                ],
            }
            (root / "products.json").write_text(json.dumps(payload), encoding="utf-8")
            first = StringIO()
            call_command("import_catalog_folder", str(root), stdout=first)
            self.assertIn("добавлено: 1", first.getvalue())
            self.assertIn("не заполнено: единица", first.getvalue())
            product = Product.objects.get(sku="ТЕСТ-ФКР")
            self.assertEqual(product.name, "ТЕСТ Гроб Кремона")
            self.assertEqual(str(product.default_price), "23000.00")
            self.assertEqual(product.group.name, "Гробы лакированные стандартные")
            self.assertEqual(product.section.name, "Гробы")
            self.assertEqual(product.unit, "")
            self.assertTrue(product.image.endswith("/one.jpg"))
            self.assertTrue((settings.BASE_DIR.parent / "frontend" / "public" / product.image.lstrip("/")).is_file())
            payload["products"][0]["name"] = "ТЕСТ Гроб Кремона светлый"
            (root / "products.json").write_text(json.dumps(payload), encoding="utf-8")
            second = StringIO()
            call_command("import_catalog_folder", str(root), stdout=second)
            self.assertIn("добавлено: 0", second.getvalue())
            self.assertIn("обновлено: 1", second.getvalue())
            self.assertEqual(Product.objects.filter(sku="ТЕСТ-ФКР").count(), 1)
            product.refresh_from_db()
            self.assertEqual(product.name, "ТЕСТ Гроб Кремона светлый")
            third = StringIO()
            call_command("import_catalog_folder", str(root), stdout=third)
            self.assertIn("пропущено: 1", third.getvalue())
            self.assertIn("уже совпадает", third.getvalue())
            self.assertEqual(Product.objects.filter(sku="ТЕСТ-ФКР").count(), 1)
            copied = settings.BASE_DIR.parent / "frontend" / "public" / "catalog" / "test-groby" / "one.jpg"
            copied.unlink(missing_ok=True)
            copied.parent.rmdir()
        with self.assertRaises(CommandError):
            call_command("import_catalog_folder", "/tmp/ritual-catalog-missing-path")

    def test_feedback_form_opens_message_thread_and_callback(self):
        anon = APIClient()
        missing = anon.post("/api/feedback/", {}, format="json")
        self.assertEqual(missing.status_code, 400)
        asked = anon.post(
            "/api/feedback/",
            {
                "person_name": "ТЕСТ С формы",
                "phone": "+7 000 777-00-01",
                "body": "ТЕСТ. Нужен звонок",
                "reply_by": "call",
            },
            format="json",
        )
        self.assertEqual(asked.status_code, 201, asked.data)
        self.assertTrue(asked.data["number"].startswith("ОБР"))
        token = asked.data["token"]
        appeal = Appeal.objects.get(number=asked.data["number"])
        self.assertEqual(appeal.channel, Appeal.Channel.CALL)
        self.assertTrue(appeal.tasks.filter(kind=StaffTask.Kind.CALLBACK).exists())
        dispatcher = self.as_user(self.dispatcher)
        calls = dispatcher.get("/api/calls/")
        self.assertTrue(any(item["id"] == appeal.id for item in calls.data["callback_requests"]))
        messages = dispatcher.get("/api/messages/")
        self.assertEqual(messages.status_code, 200, messages.data)
        self.assertEqual(messages.data["threads"][0]["appeal_id"], appeal.id)
        self.assertTrue(messages.data["threads"][0]["waiting"])
        reply = dispatcher.post(
            f"/api/appeals/{appeal.id}/messages/",
            {"text": "ТЕСТ. Перезвоним"},
            format="json",
        )
        self.assertEqual(reply.status_code, 201, reply.data)
        seen = anon.get(f"/api/feedback/{token}/")
        self.assertEqual(seen.status_code, 200, seen.data)
        self.assertEqual(seen.data["messages"][-1]["body"], "ТЕСТ. Перезвоним")
        self.assertNotIn("phone", seen.data)
        again = anon.post(f"/api/feedback/{token}/", {"text": "ТЕСТ. Жду звонка"}, format="json")
        self.assertEqual(again.status_code, 201, again.data)
        self.assertEqual(self.as_user(self.agent).get("/api/messages/").status_code, 403)
        self.assertEqual(anon.get("/api/feedback/нет-такого/").status_code, 404)
        written = anon.post(
            "/api/feedback/",
            {
                "person_name": "ТЕСТ Письмо",
                "phone": "+7 000 777-00-02",
                "body": "ТЕСТ. Напишите сюда",
                "reply_by": "message",
            },
            format="json",
        )
        self.assertEqual(written.status_code, 201, written.data)
        letter = Appeal.objects.get(number=written.data["number"])
        self.assertEqual(letter.channel, Appeal.Channel.SITE)
        self.assertFalse(letter.tasks.filter(kind=StaffTask.Kind.CALLBACK).exists())
        self.assertTrue(letter.tasks.filter(kind=StaffTask.Kind.PROCESS).exists())

    def test_site_chat_telegram_and_max_share_the_inbox(self):
        from unittest.mock import patch

        from django.test import override_settings

        anon = APIClient()
        opened = anon.post(
            "/api/feedback/",
            {
                "person_name": "ТЕСТ Чат",
                "phone": "+7 000 777-10-01",
                "body": "ТЕСТ. Вопрос в чате сайта",
                "reply_by": "message",
                "place": "chat",
            },
            format="json",
        )
        self.assertEqual(opened.status_code, 201, opened.data)
        chat = Appeal.objects.get(number=opened.data["number"])
        self.assertEqual(chat.messenger, "site")
        self.assertFalse(chat.tasks.filter(kind=StaffTask.Kind.CALLBACK).exists())
        dispatcher = self.as_user(self.dispatcher)
        with override_settings(TELEGRAM_WEBHOOK_SECRET="sek", MAX_WEBHOOK_SECRET="maxsek", TELEGRAM_BOT_TOKEN="", MAX_BOT_TOKEN=""):
            denied = anon.post(
                "/api/channels/telegram/",
                {"message": {"message_id": 1, "text": "чужой", "chat": {"id": 7}, "from": {"id": 7, "first_name": "Чужой"}}},
                format="json",
                HTTP_X_TELEGRAM_BOT_API_SECRET_TOKEN="wrong",
            )
            self.assertEqual(denied.status_code, 403)
            first = anon.post(
                "/api/channels/telegram/",
                {
                    "update_id": 1,
                    "message": {
                        "message_id": 11,
                        "text": "ТЕСТ. Здравствуйте из Telegram",
                        "chat": {"id": 4242, "type": "private"},
                        "from": {"id": 4242, "first_name": "Иван", "last_name": "ТЕСТ"},
                    },
                },
                format="json",
                HTTP_X_TELEGRAM_BOT_API_SECRET_TOKEN="sek",
            )
            self.assertEqual(first.status_code, 200, first.data)
            again = anon.post(
                "/api/channels/telegram/",
                {
                    "update_id": 1,
                    "message": {
                        "message_id": 11,
                        "text": "ТЕСТ. Здравствуйте из Telegram",
                        "chat": {"id": 4242, "type": "private"},
                        "from": {"id": 4242, "first_name": "Иван"},
                    },
                },
                format="json",
                HTTP_X_TELEGRAM_BOT_API_SECRET_TOKEN="sek",
            )
            self.assertEqual(again.status_code, 200)
            telegram = Appeal.objects.get(messenger="telegram", external_chat_id="4242")
            self.assertEqual(telegram.client_messages.count(), 1)
            anon.post(
                "/api/channels/telegram/",
                {
                    "message": {
                        "message_id": 12,
                        "text": "ТЕСТ. Второе",
                        "chat": {"id": 4242, "type": "private"},
                        "from": {"id": 4242, "first_name": "Иван"},
                    },
                },
                format="json",
                HTTP_X_TELEGRAM_BOT_API_SECRET_TOKEN="sek",
            )
            self.assertEqual(telegram.client_messages.count(), 2)
            max_denied = anon.post(
                "/api/channels/max/",
                {"update_type": "message_created"},
                format="json",
                HTTP_X_MAX_BOT_API_SECRET="wrong",
            )
            self.assertEqual(max_denied.status_code, 403)
            max_in = anon.post(
                "/api/channels/max/",
                {
                    "update_type": "message_created",
                    "message": {
                        "sender": {"user_id": 90, "first_name": "Ольга", "is_bot": False},
                        "recipient": {"chat_id": 5, "chat_type": "dialog", "user_id": 90},
                        "body": {"mid": "m-1", "text": "ТЕСТ. Пишу из MAX"},
                    },
                },
                format="json",
                HTTP_X_MAX_BOT_API_SECRET="maxsek",
            )
            self.assertEqual(max_in.status_code, 200, max_in.data)
        inbox = dispatcher.get("/api/messages/")
        labels = {row["messenger"] for row in inbox.data["threads"]}
        self.assertIn("site", labels)
        self.assertIn("telegram", labels)
        self.assertIn("max", labels)
        self.assertFalse(inbox.data["channels"][1]["connected"])
        only_max = dispatcher.get("/api/messages/?messenger=max")
        self.assertEqual({row["messenger"] for row in only_max.data["threads"]}, {"max"})
        reply = dispatcher.post(f"/api/appeals/{telegram.id}/messages/", {"text": "ТЕСТ. Ответ в Telegram"}, format="json")
        self.assertEqual(reply.status_code, 201, reply.data)
        outgoing = reply.data["messages"][-1]
        self.assertFalse(outgoing["delivered"])
        self.assertIn("не подключён", outgoing["delivery_note"])
        with override_settings(TELEGRAM_BOT_TOKEN="token-test"), patch("crm.services._post_json", return_value=(200, "ok")):
            sent = dispatcher.post(f"/api/appeals/{telegram.id}/messages/", {"text": "ТЕСТ. Ушло"}, format="json")
        self.assertEqual(sent.status_code, 201, sent.data)
        self.assertTrue(sent.data["messages"][-1]["delivered"])
        self.assertEqual(sent.data["messages"][-1]["delivery_note"], "")

    def test_agent_and_director_create_appeal_and_payment_marks_stay_visible(self):
        agent = self.as_user(self.agent)
        created = agent.post(
            "/api/appeals/",
            {
                "person_name": "ТЕСТ Заказчик агента",
                "phone": "+7 000 901-00-01",
                "summary": "ТЕСТ. Агент создал заявку",
                "declared_kind": "recommendation",
                "recommender_name": "ТЕСТ Рекомендатель",
                "is_test": True,
            },
            format="json",
        )
        self.assertEqual(created.status_code, 201, created.data)
        self.assertEqual(created.data["agent"]["id"], self.agent.id)
        self.assertEqual(created.data["recommender"]["name"], "ТЕСТ Рекомендатель")
        self.assertEqual(created.data["source"]["name"], "Рекомендация")
        removed = agent.delete(f"/api/appeals/{created.data['id']}/")
        self.assertEqual(removed.status_code, 403)
        self.assertTrue(Appeal.objects.filter(pk=created.data["id"]).exists())
        repeat = agent.post(
            "/api/appeals/",
            {
                "person_name": "ТЕСТ Повтор",
                "phone": "+7 000 901-00-02",
                "summary": "ТЕСТ. Повторная заявка",
                "declared_kind": "repeat",
                "is_test": True,
            },
            format="json",
        )
        self.assertEqual(repeat.status_code, 201, repeat.data)
        self.assertTrue(repeat.data["is_repeat"])
        company = agent.post(
            "/api/appeals/",
            {
                "person_name": "ТЕСТ Компания",
                "phone": "+7 000 901-00-03",
                "summary": "ТЕСТ. Заказ компании",
                "declared_kind": "company",
                "is_test": True,
            },
            format="json",
        )
        self.assertEqual(company.status_code, 201, company.data)
        self.assertEqual(company.data["source"]["name"], "Заказ компании")
        order_removed = agent.delete(f"/api/orders/{self.own.id}/")
        self.assertEqual(order_removed.status_code, 403)
        director = self.as_user(self.director)
        own = director.post(
            "/api/appeals/",
            {
                "person_name": "ТЕСТ От директора",
                "phone": "+7 000 901-00-03",
                "summary": "ТЕСТ. Директор создал",
                "is_test": True,
            },
            format="json",
        )
        self.assertEqual(own.status_code, 201, own.data)
        edited = director.patch(
            f"/api/appeals/{own.data['id']}/",
            {"summary": "ТЕСТ. Директор поправил"},
            format="json",
        )
        self.assertEqual(edited.status_code, 200, edited.data)
        self.assertEqual(edited.data["summary"], "ТЕСТ. Директор поправил")
        dispatcher = self.as_user(self.dispatcher)
        recorded = dispatcher.post(
            "/api/calls/",
            {
                "direction": "incoming",
                "phone": "+7 000 901-00-01",
                "person_name": "ТЕСТ Заказчик агента",
                "appeal_id": created.data["id"],
                "note": "ТЕСТ. Разговор принят",
                "is_test": True,
                "recording": SimpleUploadedFile("talk.txt", b"test-recording"),
            },
            format="multipart",
        )
        self.assertEqual(recorded.status_code, 201, recorded.data)
        self.assertEqual(recorded.data["appeal"]["id"], created.data["id"])
        self.assertEqual(Appeal.objects.filter(phone__contains="901-00-01").count(), 1)
        self.assertEqual(agent.get(recorded.data["download_url"]).status_code, 403)
        self.assertEqual(director.get(recorded.data["download_url"]).status_code, 200)
        checkout = agent.post(
            "/api/orders/checkout/",
            {
                "customer_name": "ТЕСТ Заказчик оплаты",
                "pay_when": "card",
                "pay_coverage": "partial",
                "lines": [],
            },
            format="json",
        )
        self.assertEqual(checkout.status_code, 201, checkout.data)
        self.assertEqual(checkout.data["pay_coverage"], "partial")
        self.assertEqual(checkout.data["pay_coverage_label"], "Частичная")
        self.assertEqual(checkout.data["payment_made_label"], "Оплата не произведена")
        order_id = checkout.data["id"]
        Order.objects.filter(pk=order_id).update(settlement_status=Order.Settlement.SETTLED)
        for client, sees_payment in (
            (agent, True),
            (dispatcher, False),
            (director, True),
            (self.as_user(self.admin), True),
        ):
            card = client.get(f"/api/orders/{order_id}/")
            self.assertEqual(card.status_code, 200, card.data)
            self.assertEqual(card.data["pay_coverage"], "partial")
            self.assertEqual(card.data["pay_coverage_label"], "Частичная")
            if sees_payment:
                self.assertEqual(card.data["payment_made_label"], "Оплата произведена")
                self.assertEqual(card.data["settlement_status"], Order.Settlement.SETTLED)
            else:
                self.assertIsNone(card.data["payment_made_label"])
                self.assertIsNone(card.data["settlement_status"])

    def test_morgue_on_appeal_and_order_and_desk_dispatcher(self):
        from .models import Place

        morgue = Place.objects.create(name="ТЕСТ Морг заявки", address="ТЕСТ набережная 2", is_morgue=True, is_test=True)
        director = self.as_user(self.director)
        created = director.post(
            "/api/appeals/",
            {
                "person_name": "ТЕСТ Заказчик морга",
                "phone": "+7 000 901-00-40",
                "summary": "ТЕСТ. Заявка с моргом",
                "morgue_id": morgue.id,
                "dispatcher_id": self.dispatcher.id,
                "is_test": True,
            },
            format="json",
        )
        self.assertEqual(created.status_code, 201, created.data)
        self.assertEqual(created.data["morgue"]["id"], morgue.id)
        refused = director.post(
            "/api/appeals/",
            {
                "person_name": "ТЕСТ Чужой диспетчер",
                "phone": "+7 000 901-00-41",
                "summary": "ТЕСТ. Агента нельзя поставить диспетчером",
                "dispatcher_id": self.agent.id,
                "is_test": True,
            },
            format="json",
        )
        self.assertEqual(refused.status_code, 403, refused.data)
        dispatcher = self.as_user(self.dispatcher)
        logistician = self.as_user(self.admin)
        opened = dispatcher.post(
            f"/api/appeals/{created.data['id']}/create-order/",
            {},
            format="json",
        )
        self.assertEqual(opened.status_code, 201, opened.data)
        self.assertEqual(opened.data["morgue"]["id"], morgue.id)
        filled = director.patch(
            f"/api/orders/{opened.data['id']}/",
            {
                "client_email": "test@example.com",
                "client_address": "ТЕСТ адрес",
                "route": "ТЕСТ морг — кладбище",
                "burial_method": "cremation",
                "origin_kind": "walk_in",
                "pay_when": "sbp",
                "pay_coverage": "full",
            },
            format="json",
        )
        self.assertEqual(filled.status_code, 200, filled.data)
        self.assertEqual(filled.data["origin_kind"], "walk_in")
        self.assertEqual(filled.data["burial_method"], "cremation")
        self.assertEqual(filled.data["pay_when"], "sbp")
        self.assertEqual(filled.data["pay_coverage"], "full")
        agent = self.as_user(self.agent)
        other = Place.objects.create(name="ТЕСТ Морг агента", is_morgue=True, is_test=True)
        changed = agent.patch(
            f"/api/orders/{self.own.id}/",
            {"morgue_id": other.id},
            format="json",
        )
        self.assertEqual(changed.status_code, 200, changed.data)
        self.assertEqual(changed.data["morgue"]["id"], other.id)
        again = agent.patch(
            f"/api/orders/{self.own.id}/",
            {"morgue_id": morgue.id},
            format="json",
        )
        self.assertEqual(again.status_code, 200, again.data)
        self.assertEqual(again.data["morgue"]["id"], morgue.id)
        desk_move = dispatcher.patch(
            f"/api/orders/{opened.data['id']}/",
            {"morgue_id": other.id},
            format="json",
        )
        self.assertEqual(desk_move.status_code, 200, desk_move.data)
        self.assertEqual(desk_move.data["morgue"]["id"], other.id)
        Order.objects.filter(pk=opened.data["id"]).update(stage=Order.Stage.IN_WORK)
        moved = logistician.patch(
            f"/api/orders/{opened.data['id']}/",
            {"morgue_id": other.id},
            format="json",
        )
        self.assertEqual(moved.status_code, 200, moved.data)
        self.assertEqual(moved.data["morgue"]["id"], other.id)

    def test_burial_place_follows_the_morgue_choice(self):
        from crm.cemetery_import import replace_cemetery_list
        from crm.models import Appeal, Assignment, Place

        cemetery = Place.objects.get(name="Крематорий Шафировский 12", is_cemetery=True)
        self.assertFalse(cemetery.is_morgue)
        south = Place.objects.get(name="Южное", is_cemetery=True)
        self.assertEqual(south.address, "Московский р-н (у границы с Ленобластью), Волхонское шоссе, 1")
        petro = Place.objects.get(name="Петро-Славянка", is_cemetery=True)
        self.assertEqual(petro.address, "Петро-Славянка")
        for user in (self.agent, self.dispatcher, self.admin, self.director):
            listed = self.as_user(user).get("/api/orders/checkout/")
            self.assertEqual(listed.status_code, 200, listed.data)
            names = {row["name"] for row in listed.data["cemeteries"]}
            self.assertEqual(len(listed.data["cemeteries"]), 54)
            self.assertIn(cemetery.id, {row["id"] for row in listed.data["cemeteries"]})
            self.assertIn("Тарховское", names)
            self.assertNotIn(cemetery.id, {row["id"] for row in listed.data["morgues"]})
            self.assertNotIn("Южное", {row["name"] for row in listed.data["morgues"]})
        agent = self.as_user(self.agent)
        saved = agent.patch(
            f"/api/orders/{self.own.id}/",
            {"burial_place_id": cemetery.id},
            format="json",
        )
        self.assertEqual(saved.status_code, 200, saved.data)
        self.assertEqual(saved.data["burial_place"]["name"], "Крематорий Шафировский 12")
        morgue = Place.objects.filter(is_morgue=True).first()
        refused = agent.patch(
            f"/api/orders/{self.own.id}/",
            {"burial_place_id": morgue.id},
            format="json",
        )
        self.assertEqual(refused.status_code, 400)
        director = self.as_user(self.director)
        created = director.post(
            "/api/appeals/",
            {
                "person_name": "ТЕСТ Заказчик места",
                "phone": "+7 000 901-00-41",
                "summary": "ТЕСТ. Заявка с местом погребения",
                "burial_place_id": cemetery.id,
                "dispatcher_id": self.dispatcher.id,
                "is_test": True,
            },
            format="json",
        )
        self.assertEqual(created.status_code, 201, created.data)
        self.assertEqual(created.data["burial_place"]["id"], cemetery.id)
        dispatcher = self.as_user(self.dispatcher)
        opened = dispatcher.post(
            "/api/orders/",
            {"appeal_id": created.data["id"], "agent_id": self.agent.id, "is_test": True},
            format="json",
        )
        self.assertEqual(opened.status_code, 201, opened.data)
        self.assertEqual(opened.data["burial_place"]["id"], cemetery.id)
        moved = dispatcher.patch(
            f"/api/orders/{opened.data['id']}/",
            {"burial_place_id": None},
            format="json",
        )
        self.assertEqual(moved.status_code, 200, moved.data)
        self.assertIsNone(moved.data["burial_place"])
        Order.objects.filter(pk=opened.data["id"]).update(stage=Order.Stage.IN_WORK)
        logistician = self.as_user(self.admin)
        restored = logistician.patch(
            f"/api/orders/{opened.data['id']}/",
            {"burial_place_id": cemetery.id},
            format="json",
        )
        self.assertEqual(restored.status_code, 200, restored.data)
        self.assertEqual(restored.data["burial_place"]["id"], cemetery.id)
        checkout = agent.post(
            "/api/orders/checkout/",
            {
                "customer_name": "ТЕСТ Заказчик крематория",
                "pay_when": "cash",
                "pay_coverage": "full",
                "lines": [],
                "burial_place_id": cemetery.id,
            },
            format="json",
        )
        self.assertEqual(checkout.status_code, 201, checkout.data)
        self.assertEqual(checkout.data["burial_place"]["id"], cemetery.id)
        self.assertTrue(checkout.data["checked_out"])
        locked = agent.patch(
            f"/api/orders/{checkout.data['id']}/",
            {"burial_place_id": None},
            format="json",
        )
        self.assertEqual(locked.status_code, 403)
        still_locked = director.patch(
            f"/api/orders/{checkout.data['id']}/",
            {"burial_place_id": None},
            format="json",
        )
        self.assertEqual(still_locked.status_code, 403)
        opened_edit = director.post(
            f"/api/orders/{checkout.data['id']}/editing/",
            {"open": True},
            format="json",
        )
        self.assertEqual(opened_edit.status_code, 200, opened_edit.data)
        director_edit = director.patch(
            f"/api/orders/{checkout.data['id']}/",
            {"burial_place_id": None},
            format="json",
        )
        self.assertEqual(director_edit.status_code, 200, director_edit.data)
        self.assertIsNone(director_edit.data["burial_place"])
        unused = Place.objects.create(name="ТЕСТ Старое кладбище", is_cemetery=True, is_test=False)
        used = Place.objects.create(name="ТЕСТ Кладбище в заказе", is_cemetery=True, is_test=False)
        self.own.burial_place = used
        self.own.save(update_fields=["burial_place"])
        replace_cemetery_list(
            Place,
            Order,
            Appeal,
            Assignment,
            [{"name": "Крематорий Шафировский 12", "address": ""}],
        )
        self.assertFalse(Place.objects.filter(pk=unused.id).exists())
        used.refresh_from_db()
        self.assertFalse(used.is_cemetery)
        self.own.refresh_from_db()
        self.assertEqual(self.own.burial_place_id, used.id)
        self.assertTrue(Place.objects.filter(name="Крематорий Шафировский 12", is_cemetery=True).exists())

    def test_director_deletes_order_from_the_appeal_and_others_only_request(self):
        from .models import Notification

        appeal = Appeal.objects.create(
            number="ОБР-УДАЛ-1",
            summary="ТЕСТ. Обращение с заказом",
            status=Appeal.Status.IN_PROGRESS,
            agent=self.agent,
            is_test=True,
        )
        order = Order.objects.create(
            number="ЗАК-УДАЛ-1",
            appeal=appeal,
            agent=self.agent,
            stage=Order.Stage.IN_WORK,
            is_test=True,
        )
        director = self.as_user(self.director)
        listed = director.get(f"/api/orders/?appeal={appeal.id}")
        self.assertEqual(listed.status_code, 200, listed.data)
        row = next(item for item in listed.data["results"] if item["id"] == order.id)
        self.assertTrue(row["access"]["delete_order"])
        self.assertFalse(row["access"]["request_change"])
        self.assertFalse(row["access"]["request_cancellation"])
        for user in (self.dispatcher, self.admin, self.agent):
            client = self.as_user(user)
            seen = client.get(f"/api/orders/?appeal={appeal.id}")
            self.assertEqual(seen.status_code, 200, seen.data)
            item = next(entry for entry in seen.data["results"] if entry["id"] == order.id)
            self.assertFalse(item["access"]["delete_order"])
            self.assertTrue(item["access"]["request_cancellation"])
            self.assertEqual(client.delete(f"/api/orders/{order.id}/").status_code, 403)
        dispatcher = self.as_user(self.dispatcher)
        changed = dispatcher.post(
            f"/api/orders/{order.id}/change-request/",
            {"text": "ТЕСТ. Поправить состав"},
            format="json",
        )
        self.assertEqual(changed.status_code, 201, changed.data)
        asked = dispatcher.post(
            f"/api/orders/{order.id}/cancellation-request/",
            {"reason": "ТЕСТ. Просьба аннулировать"},
            format="json",
        )
        self.assertEqual(asked.status_code, 200, asked.data)
        self.assertTrue(Notification.objects.filter(order=order, text__contains="аннуляцию").exists())
        refused = director.post(
            f"/api/orders/{order.id}/cancellation-request/",
            {"reason": "ТЕСТ. Директор не просит"},
            format="json",
        )
        self.assertEqual(refused.status_code, 400)
        removed = director.delete(f"/api/orders/{order.id}/")
        self.assertEqual(removed.status_code, 204)
        self.assertTrue(HistoryEntry.objects.filter(order=order, field="deleted_at").exists())
        self.assertFalse(Notification.objects.filter(order=order).exists())
        self.assertEqual(director.get(f"/api/appeals/{appeal.id}/").status_code, 200)
        self.assertEqual(director.get(f"/api/orders/?appeal={appeal.id}").data["results"], [])
        self.assertEqual(director.get(f"/api/orders/{order.id}/").status_code, 404)
        self.assertEqual(self.as_user(self.agent).get(f"/api/orders/{order.id}/").status_code, 404)
        self.assertEqual(self.as_user(self.admin).get(f"/api/orders/{order.id}/").status_code, 404)
        board = director.get("/api/dashboard/")
        self.assertFalse(any(item["id"] == order.id for item in board.data["cancellation_requests"]))

    def test_cash_book_and_agent_percent_follow_the_order_sum(self):
        from datetime import date
        from decimal import Decimal

        from .models import OrderLine, Payment
        from .services import agent_commission

        self.assertEqual(agent_commission("200000"), Decimal("30000.00"))
        self.assertEqual(agent_commission("200000.01"), Decimal("36000.00"))
        self.assertEqual(agent_commission("0"), Decimal("0.00"))
        OrderLine.objects.create(order=self.own, name="ТЕСТ Обычный", quantity=1, price="100000.00")
        big = Order.objects.create(
            number="ЗАК-ПРОЦ-1",
            agent=self.agent,
            stage=Order.Stage.IN_WORK,
            is_test=True,
        )
        OrderLine.objects.create(order=big, name="ТЕСТ Крупный", quantity=1, price="250000.00")
        edge = Order.objects.create(
            number="ЗАК-ПРОЦ-2",
            agent=self.agent,
            stage=Order.Stage.IN_WORK,
            is_test=True,
        )
        OrderLine.objects.create(order=edge, name="ТЕСТ Порог", quantity=1, price="200000.00")
        cancelled = Order.objects.create(
            number="ЗАК-ПРОЦ-3",
            agent=self.agent,
            stage=Order.Stage.CANCELLED,
            is_test=True,
        )
        OrderLine.objects.create(order=cancelled, name="ТЕСТ Аннулирован", quantity=1, price="100000.00")
        removed = Order.objects.create(
            number="ЗАК-ПРОЦ-4",
            agent=self.agent,
            stage=Order.Stage.IN_WORK,
            is_test=True,
            deleted_at=timezone.now(),
        )
        OrderLine.objects.create(order=removed, name="ТЕСТ Удалён", quantity=1, price="100000.00")
        Payment.objects.create(
            order=self.own,
            amount="500.00",
            paid_on=date.today(),
            method=Payment.Method.CASH,
        )
        Payment.objects.create(
            order=self.own,
            amount="200.00",
            paid_on=date.today(),
            method=Payment.Method.CARD,
            reconciled=True,
        )
        Payment.objects.create(
            order=big,
            amount="80.00",
            paid_on=date.today(),
            method=Payment.Method.TERMINAL,
        )
        Payment.objects.create(
            order=self.own,
            amount="50.00",
            paid_on=date.today(),
            method=Payment.Method.CARD,
            awaiting_provider=True,
        )
        director = self.as_user(self.director)
        book = director.get("/api/cash/")
        self.assertEqual(book.status_code, 200, book.data)
        self.assertEqual(book.data["orders_total"], "550000.00")
        self.assertEqual(book.data["debit"], "550000.00")
        self.assertEqual(book.data["credit"], "780.00")
        self.assertEqual(book.data["revenue"], "780.00")
        self.assertEqual(book.data["cash_on_hand"], "500.00")
        self.assertEqual(book.data["card_paid"], "280.00")
        self.assertEqual(book.data["total"], "500.00")
        own_row = next(row for row in book.data["rows"] if row["order_id"] == self.own.id)
        self.assertEqual(own_row["debit"], "100000.00")
        self.assertEqual(own_row["credit"], "700.00")
        self.assertNotIn(removed.id, {row["order_id"] for row in book.data["rows"]})
        self.assertNotIn(cancelled.id, {row["order_id"] for row in book.data["rows"]})
        agent = self.as_user(self.agent)
        own_cash = agent.get("/api/cash/")
        self.assertEqual(own_cash.status_code, 200, own_cash.data)
        self.assertEqual(own_cash.data["orders_total"], "550000.00")
        self.assertNotIn(self.foreign.id, {row["order_id"] for row in own_cash.data["rows"]})
        self.assertEqual(self.as_user(self.admin).get("/api/cash/").status_code, 403)
        kpi = director.get("/api/kpi/")
        self.assertEqual(kpi.status_code, 200, kpi.data)
        mine = next(row for row in kpi.data["agents"] if row["agent_id"] == self.agent.id)
        self.assertEqual(mine["orders_total"], "550000.00")
        self.assertEqual(mine["agent_percent"], "90000.00")
        hidden = self.as_user(self.dispatcher).get("/api/kpi/")
        self.assertEqual(hidden.status_code, 200, hidden.data)
        self.assertTrue(hidden.data["agents"])
        self.assertNotIn("orders_total", hidden.data["agents"][0])
        self.assertNotIn("agent_percent", hidden.data["agents"][0])
        own_kpi = agent.get("/api/kpi/")
        self.assertEqual(own_kpi.data["agents"][0]["orders_total"], "550000.00")
        self.assertEqual(own_kpi.data["agents"][0]["agent_percent"], "90000.00")

    def test_grave_cross_cards_use_the_new_photos(self):
        from .models import Product

        expected = {
            "КДЛ-120": "/catalog/kresty-listvennitsa/kdl-120.jpg",
            "КДЯ-04": "/catalog/kresty-yasen/kdy-04.jpg",
            "КДД-180Г": "/catalog/kresty-dub/kdd-180g.jpg",
            "КДЯ-10": "/catalog/kresty-yasen/kdy-10.jpg",
        }
        for sku, image in expected.items():
            product = Product.objects.get(sku=sku)
            self.assertEqual(product.image, image)
            self.assertFalse(product.is_hidden)
            self.assertEqual(product.section.name, "Кресты на могилу")
            self.assertEqual(product.group.name, "Дубовые кресты")


class IPhoneCabinetTests(SimpleTestCase):
    def test_coop_does_not_blank_iphone_safari(self):
        self.assertIsNone(settings.SECURE_CROSS_ORIGIN_OPENER_POLICY)

    def test_phone_worker_does_not_intercept_scripts(self):
        worker = (Path(settings.BASE_DIR).parent / "frontend" / "public" / "sw.js").read_text(encoding="utf-8")
        self.assertNotIn("event.respondWith", worker)
        script = (Path(settings.BASE_DIR).parent / "frontend" / "src" / "main.tsx").read_text(encoding="utf-8")
        self.assertNotIn("serviceWorker.register", script)

    def test_nginx_serves_phone_scripts_directly(self):
        conf = (Path(settings.BASE_DIR).parent / "deploy" / "ritual-crm.site.conf").read_text(encoding="utf-8")
        self.assertIn("listen 443 ssl http2;", conf)
        self.assertIn("ssl_buffer_size 16k;", conf)
        self.assertIn("text/javascript", conf)
        self.assertIn("root /opt/ritual-crm-actions/live/current/frontend/dist;", conf)
        self.assertIn("location ^~ /cabinet/", conf)
        self.assertIn('add_header Cache-Control "public, max-age=31536000, immutable";', conf)
        self.assertIn("location = /sw.js", conf)
        self.assertIn('add_header Cache-Control "no-cache";', conf)
        self.assertNotIn("ssl_buffer_size 1024", conf)
        self.assertNotIn("/opt/ritual-crm/frontend", conf)

    def test_missing_script_is_not_the_html_shell(self):
        from tempfile import TemporaryDirectory

        from config.urls import frontend_app

        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "index.html").write_text("<!doctype html><title>Кабинет</title>", encoding="utf-8")
            script = root / "cabinet" / "app.js"
            script.parent.mkdir()
            body = b"console.log(1)\n" * 50
            script.write_bytes(body)
            import gzip

            script.with_name("app.js.gz").write_bytes(gzip.compress(body))
            (root / "sw.js").write_text("/* worker */\n", encoding="utf-8")
            with override_settings(FRONTEND_DIST=root):
                page = frontend_app(RequestFactory().get("/"), "")
                asset = frontend_app(RequestFactory().get("/cabinet/app.js"), "cabinet/app.js")
                packed = frontend_app(
                    RequestFactory().get("/cabinet/app.js", HTTP_ACCEPT_ENCODING="gzip"),
                    "cabinet/app.js",
                )
                missing = frontend_app(RequestFactory().get("/cabinet/gone.js"), "cabinet/gone.js")
                order = frontend_app(RequestFactory().get("/orders/12"), "orders/12")
                worker = frontend_app(RequestFactory().get("/sw.js"), "sw.js")
        self.assertNotIn("Content-Disposition", page)
        self.assertEqual(page["Cache-Control"], "no-cache")
        self.assertIn("Кабинет", b"".join(page).decode())
        self.assertNotIn("Content-Disposition", asset)
        self.assertIn("immutable", asset["Cache-Control"])
        self.assertEqual(b"".join(asset), b"console.log(1)\n" * 50)
        self.assertEqual(packed["Content-Encoding"], "gzip")
        self.assertNotIn("Content-Disposition", packed)
        self.assertIn("javascript", packed["Content-Type"])
        self.assertEqual(missing.status_code, 404)
        self.assertEqual(order.status_code, 200)
        self.assertIn("Кабинет", b"".join(order).decode())
        self.assertEqual(worker["Cache-Control"], "no-cache")
        self.assertNotIn("Content-Disposition", worker)
