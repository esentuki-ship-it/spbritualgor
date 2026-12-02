from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("crm", "0048_muslim_blank_coffin"),
    ]

    operations = [
        migrations.AddField(
            model_name="order",
            name="pay_coverage",
            field=models.CharField(
                blank=True,
                choices=[("partial", "Частичная"), ("full", "Полная")],
                max_length=16,
                verbose_name="тип оплаты",
            ),
        ),
    ]
