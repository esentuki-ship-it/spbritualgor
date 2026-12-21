import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("crm", "0080_deceased_death_place"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="appeal",
            name="deleted_at",
            field=models.DateTimeField(blank=True, null=True, verbose_name="когда скрыли"),
        ),
        migrations.AddField(
            model_name="appeal",
            name="deleted_by",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="appeals_hidden",
                to=settings.AUTH_USER_MODEL,
                verbose_name="кто скрыл",
            ),
        ),
    ]
