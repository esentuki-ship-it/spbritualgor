from django.conf import settings
from django.db import migrations, models


def seed_contractor_limit(apps, schema_editor):
    Setting = apps.get_model("crm", "AutomationSetting")
    Setting.objects.get_or_create(
        code="contractor_accept_minutes",
        defaults={
            "title": "Минуты на подтверждение подрядчика",
            "hours": None,
            "minutes": None,
        },
    )
    User = apps.get_model("auth", "User")
    Profile = apps.get_model("crm", "StaffProfile")
    phones = {
        "agent-one": "+7 000 200-00-11",
        "agent-two": "+7 000 200-00-12",
    }
    for username, phone in phones.items():
        user = User.objects.filter(username=username).first()
        if user is None:
            continue
        profile, _created = Profile.objects.get_or_create(user=user)
        if not profile.phone:
            profile.phone = phone
            profile.save(update_fields=["phone"])


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("crm", "0008_order_statuses_and_agent_flow"),
    ]

    operations = [
        migrations.AddField(
            model_name="staffprofile",
            name="phone",
            field=models.CharField(blank=True, max_length=64, verbose_name="телефон"),
        ),
        migrations.AddField(
            model_name="assignment",
            name="accept_state",
            field=models.CharField(
                blank=True,
                choices=[
                    ("pending", "Ждёт подтверждения"),
                    ("accepted", "Подрядчик принял"),
                    ("refused", "Отказ"),
                ],
                default="",
                max_length=32,
                verbose_name="подтверждение подрядчика",
            ),
        ),
        migrations.AddField(
            model_name="assignment",
            name="sent_at",
            field=models.DateTimeField(blank=True, null=True, verbose_name="когда передали подрядчику"),
        ),
        migrations.AddField(
            model_name="assignment",
            name="contractor_responded_at",
            field=models.DateTimeField(blank=True, null=True, verbose_name="когда подрядчик ответил"),
        ),
        migrations.AddField(
            model_name="assignment",
            name="reminder_sent_at",
            field=models.DateTimeField(blank=True, null=True, verbose_name="когда напомнили логисту"),
        ),
        migrations.AddField(
            model_name="assignment",
            name="task_brief",
            field=models.JSONField(blank=True, default=dict, verbose_name="задание подрядчику"),
        ),
        migrations.RunPython(seed_contractor_limit, migrations.RunPython.noop),
    ]
