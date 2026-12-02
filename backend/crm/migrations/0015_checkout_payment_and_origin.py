from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("crm", "0014_order_checkout"),
    ]

    operations = [
        migrations.AlterField(
            model_name="order",
            name="origin_kind",
            field=models.CharField(
                blank=True,
                choices=[("own", "свой заказ"), ("company", "заказ компании")],
                max_length=32,
                verbose_name="источник заказа",
            ),
        ),
        migrations.AlterField(
            model_name="order",
            name="pay_when",
            field=models.CharField(
                blank=True,
                choices=[
                    ("cash", "наличные"),
                    ("card", "карта"),
                    ("online", "онлайн"),
                    ("sbp", "СБП"),
                ],
                max_length=32,
                verbose_name="способ оплаты",
            ),
        ),
    ]
