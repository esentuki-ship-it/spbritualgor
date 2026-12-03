from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("crm", "0058_accessory_groups"),
    ]

    operations = [
        migrations.AddField(
            model_name="order",
            name="assembled_at",
            field=models.DateTimeField(blank=True, null=True, verbose_name="заказ собран"),
        ),
        migrations.AddField(
            model_name="order",
            name="transport_marked_at",
            field=models.DateTimeField(blank=True, null=True, verbose_name="транспорт назначен"),
        ),
    ]
