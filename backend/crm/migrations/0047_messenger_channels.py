from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("crm", "0046_feedback_messages"),
    ]

    operations = [
        migrations.AddField(
            model_name="appeal",
            name="messenger",
            field=models.CharField(blank=True, max_length=16, verbose_name="мессенджер"),
        ),
        migrations.AddField(
            model_name="appeal",
            name="external_chat_id",
            field=models.CharField(blank=True, max_length=64, verbose_name="чат мессенджера"),
        ),
        migrations.AddField(
            model_name="appeal",
            name="external_user_id",
            field=models.CharField(blank=True, max_length=64, verbose_name="пользователь мессенджера"),
        ),
        migrations.AddField(
            model_name="appeal",
            name="external_chat_type",
            field=models.CharField(blank=True, max_length=16, verbose_name="тип чата"),
        ),
        migrations.AddField(
            model_name="clientmessage",
            name="external_id",
            field=models.CharField(blank=True, max_length=128, null=True, unique=True, verbose_name="номер в мессенджере"),
        ),
        migrations.AddField(
            model_name="clientmessage",
            name="delivered",
            field=models.BooleanField(default=True, verbose_name="доставлено клиенту"),
        ),
        migrations.AddField(
            model_name="clientmessage",
            name="delivery_note",
            field=models.CharField(blank=True, max_length=300, verbose_name="заметка о доставке"),
        ),
    ]
