from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("crm", "0013_product_sku_and_image"),
    ]

    operations = [
        migrations.AddField(
            model_name="order",
            name="related_order",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="repeat_orders",
                to="crm.order",
                verbose_name="связанный заказ",
            ),
        ),
        migrations.AddField(
            model_name="order",
            name="burial_method",
            field=models.CharField(
                blank=True,
                choices=[
                    ("burial", "погребение"),
                    ("cremation", "кремация"),
                    ("cargo_200", "груз 200 - самолет"),
                    ("other_city_auto", "другой город - авто"),
                ],
                max_length=32,
                verbose_name="способ захоронения",
            ),
        ),
        migrations.AddField(
            model_name="order",
            name="client_email",
            field=models.CharField(blank=True, max_length=200, verbose_name="почта заказчика"),
        ),
        migrations.AddField(
            model_name="order",
            name="client_address",
            field=models.CharField(blank=True, max_length=400, verbose_name="адрес заказчика"),
        ),
        migrations.AddField(
            model_name="order",
            name="route",
            field=models.CharField(blank=True, max_length=400, verbose_name="маршрут"),
        ),
        migrations.AddField(
            model_name="order",
            name="origin_kind",
            field=models.CharField(
                blank=True,
                choices=[
                    ("own", "свой заказ"),
                    ("walk_in", "пешеход"),
                    ("company", "от компании"),
                ],
                max_length=32,
                verbose_name="источник заказа",
            ),
        ),
        migrations.AddField(
            model_name="order",
            name="pay_when",
            field=models.CharField(
                blank=True,
                choices=[("online", "онлайн"), ("on_receipt", "при получении")],
                max_length=32,
                verbose_name="способ оплаты",
            ),
        ),
        migrations.AddField(
            model_name="orderline",
            name="delivery",
            field=models.CharField(
                blank=True,
                choices=[
                    ("pickup", "самовывоз"),
                    ("delivery", "доставка"),
                    ("hearse", "катафалк"),
                    ("extra", "доп. транспорт"),
                ],
                max_length=32,
                verbose_name="доставка позиции",
            ),
        ),
    ]
