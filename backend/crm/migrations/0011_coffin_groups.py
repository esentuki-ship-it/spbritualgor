from django.db import migrations, models


def seed_coffin_groups(apps, schema_editor):
    Section = apps.get_model("crm", "CatalogSection")
    Group = apps.get_model("crm", "CatalogGroup")
    section = Section.objects.filter(name="Гробы деревянные").first()
    if section is None:
        return
    names = [
        "Гробы обитые тканью",
        "Гробы комбинированные",
        "Гробы лакированные стандартные",
        "Гробы лакированные белые",
        "Гробы лакированные колоды (полуторные)",
        "Гробы лакированные спецколоды (двойные)",
        "Гробы двухкрышечные",
        "Гробы элитные",
        "Гробы цинковые",
        "Гробы детские",
        "Гробы мусульманские",
        "Уценка",
    ]
    for index, name in enumerate(names, start=1):
        Group.objects.get_or_create(section=section, name=name, defaults={"sort_order": index})


class Migration(migrations.Migration):
    dependencies = [
        ("crm", "0010_agent_catalog_and_change_requests"),
    ]

    operations = [
        migrations.CreateModel(
            name="CatalogGroup",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("name", models.CharField(max_length=200, verbose_name="категория")),
                ("sort_order", models.PositiveIntegerField(default=0, verbose_name="порядок")),
                (
                    "section",
                    models.ForeignKey(
                        on_delete=models.deletion.CASCADE,
                        related_name="groups",
                        to="crm.catalogsection",
                        verbose_name="раздел",
                    ),
                ),
            ],
            options={
                "verbose_name": "категория каталога",
                "verbose_name_plural": "категории каталога",
                "ordering": ["sort_order", "name"],
            },
        ),
        migrations.AddField(
            model_name="product",
            name="group",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=models.deletion.SET_NULL,
                related_name="products",
                to="crm.cataloggroup",
                verbose_name="категория",
            ),
        ),
        migrations.RunPython(seed_coffin_groups, migrations.RunPython.noop),
    ]
