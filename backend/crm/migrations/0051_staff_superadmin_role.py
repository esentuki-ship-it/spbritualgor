from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("crm", "0050_appeal_morgue"),
    ]

    operations = [
        migrations.AlterField(
            model_name="staffrole",
            name="role",
            field=models.CharField(
                choices=[
                    ("superadmin", "Суперадминистратор"),
                    ("director", "Директор"),
                    ("dispatcher", "Диспетчер"),
                    ("admin_logistician", "Администратор-логист"),
                    ("agent", "Агент"),
                ],
                max_length=32,
            ),
        ),
    ]
