from django.db import migrations


def create_settings(apps, schema_editor):
    setting = apps.get_model("crm", "AutomationSetting")
    rows = [
        ("appeal_processing_hours", "Срок задачи на обработку нового обращения, часы"),
        ("callback_hours", "Срок задачи на обратный звонок, часы"),
        ("overdue_notice_hours", "Интервал предупреждения о сроке задачи, часы"),
    ]
    for code, title in rows:
        setting.objects.get_or_create(code=code, defaults={"title": title, "hours": None})


class Migration(migrations.Migration):
    dependencies = [
        ("crm", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(create_settings, migrations.RunPython.noop),
    ]
