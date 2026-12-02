from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


STAGE_MAP = {
    "agreement": "created",
    "preparation": "in_work",
    "readiness": "handed_to_contractors",
    "execution": "supplied",
    "completion": "completed",
    "closed": "completed",
}


def forwards(apps, schema_editor):
    Order = apps.get_model("crm", "Order")
    for old, new in STAGE_MAP.items():
        Order.objects.filter(stage=old).update(stage=new)
    Source = apps.get_model("crm", "AppealSource")
    for name in ("Рекомендация", "Агент"):
        Source.objects.get_or_create(name=name, defaults={"is_test": False})
    Setting = apps.get_model("crm", "AutomationSetting")
    Setting.objects.get_or_create(
        code="agent_accept_minutes",
        defaults={"title": "Срок принятия заявки агентом, минуты", "hours": None, "minutes": None},
    )


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("crm", "0007_distribution_phone"),
    ]

    operations = [
        migrations.AddField(
            model_name="automationsetting",
            name="minutes",
            field=models.PositiveIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="appeal",
            name="is_repeat",
            field=models.BooleanField(default=False, verbose_name="повторное обращение"),
        ),
        migrations.AddField(
            model_name="appeal",
            name="assigned_at",
            field=models.DateTimeField(blank=True, null=True, verbose_name="когда назначили агента"),
        ),
        migrations.AddField(
            model_name="appeal",
            name="accepted_at",
            field=models.DateTimeField(blank=True, null=True, verbose_name="когда агент принял заявку"),
        ),
        migrations.AddField(
            model_name="appeal",
            name="attracted_by",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="attracted_appeals",
                to=settings.AUTH_USER_MODEL,
                verbose_name="привлекатель",
            ),
        ),
        migrations.AddField(
            model_name="appeal",
            name="recommender",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="recommended_appeals",
                to="crm.contact",
                verbose_name="рекомендатель",
            ),
        ),
        migrations.AddField(
            model_name="order",
            name="attracted_by",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="attracted_orders",
                to=settings.AUTH_USER_MODEL,
                verbose_name="привлекатель",
            ),
        ),
        migrations.AlterField(
            model_name="order",
            name="stage",
            field=models.CharField(
                choices=[
                    ("created", "Создан"),
                    ("handed_to_agent", "Передан агенту"),
                    ("in_work", "В работе"),
                    ("paid", "Оплачен"),
                    ("handed_to_contractors", "Передан подрядчикам"),
                    ("supplied", "Товары доставлены, транспорт назначен"),
                    ("completed", "Выполнен"),
                    ("cancelled", "Отменён"),
                ],
                default="created",
                max_length=32,
                verbose_name="этап",
            ),
        ),
        migrations.CreateModel(
            name="Complaint",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("text", models.TextField(verbose_name="рекламация")),
                ("is_test", models.BooleanField(default=False, verbose_name="тестовая запись")),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="complaints_written",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="кто записал",
                    ),
                ),
                (
                    "order",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="complaints",
                        to="crm.order",
                        verbose_name="заказ",
                    ),
                ),
            ],
            options={"ordering": ["-created_at"], "verbose_name": "рекламация", "verbose_name_plural": "рекламации"},
        ),
        migrations.CreateModel(
            name="ClientRating",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("score", models.PositiveSmallIntegerField(verbose_name="оценка")),
                ("note", models.TextField(blank=True, verbose_name="комментарий")),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="client_ratings_written",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="кто записал",
                    ),
                ),
                (
                    "order",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="client_rating",
                        to="crm.order",
                        verbose_name="заказ",
                    ),
                ),
            ],
            options={"verbose_name": "оценка клиента", "verbose_name_plural": "оценки клиентов"},
        ),
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
