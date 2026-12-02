from django.conf import settings
from django.db import migrations, models


def seed_sections(apps, schema_editor):
    Section = apps.get_model("crm", "CatalogSection")
    names = [
        "Гробы деревянные",
        "Кресты на могилу",
        "Урны для праха",
        "Венки ритуальные",
        "Аксессуары и фоторамки",
        "Венки из живых цветов",
        "Одежда ритуальная",
        "Текстиль в гроб",
        "Фурнитура",
    ]
    for index, name in enumerate(names, start=1):
        Section.objects.get_or_create(name=name, defaults={"sort_order": index})


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("crm", "0009_logistician_desk"),
    ]

    operations = [
        migrations.CreateModel(
            name="CatalogSection",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("name", models.CharField(max_length=200, verbose_name="раздел")),
                ("sort_order", models.PositiveIntegerField(default=0, verbose_name="порядок")),
            ],
            options={
                "verbose_name": "раздел каталога",
                "verbose_name_plural": "разделы каталога",
                "ordering": ["sort_order", "name"],
            },
        ),
        migrations.AddField(
            model_name="product",
            name="section",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=models.deletion.SET_NULL,
                related_name="products",
                to="crm.catalogsection",
                verbose_name="раздел",
            ),
        ),
        migrations.CreateModel(
            name="OrderChangeRequest",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("text", models.TextField(verbose_name="что поправить")),
                (
                    "state",
                    models.CharField(
                        choices=[("pending", "Ждёт директора"), ("read", "Директор прочитал")],
                        default="pending",
                        max_length=16,
                        verbose_name="состояние",
                    ),
                ),
                ("read_at", models.DateTimeField(blank=True, null=True, verbose_name="прочитан")),
                (
                    "author",
                    models.ForeignKey(
                        null=True,
                        on_delete=models.deletion.SET_NULL,
                        related_name="order_change_requests",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="автор",
                    ),
                ),
                (
                    "order",
                    models.ForeignKey(
                        on_delete=models.deletion.CASCADE,
                        related_name="change_requests",
                        to="crm.order",
                        verbose_name="заказ",
                    ),
                ),
                (
                    "read_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=models.deletion.SET_NULL,
                        related_name="read_order_change_requests",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="прочитал",
                    ),
                ),
            ],
            options={
                "verbose_name": "запрос на правку",
                "verbose_name_plural": "запросы на правку",
                "ordering": ["-created_at", "-id"],
            },
        ),
        migrations.RunPython(seed_sections, migrations.RunPython.noop),
    ]
