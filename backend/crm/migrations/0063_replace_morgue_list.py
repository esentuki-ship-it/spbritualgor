from django.db import migrations


def replace_morgues(apps, schema_editor):
    from crm.morgue_import import morgue_rows, replace_morgue_list

    replace_morgue_list(
        apps.get_model("crm", "Place"),
        apps.get_model("crm", "Order"),
        apps.get_model("crm", "Appeal"),
        apps.get_model("crm", "Assignment"),
        morgue_rows(),
    )


class Migration(migrations.Migration):

    dependencies = [
        ("crm", "0062_order_editing_lock"),
    ]

    operations = [
        migrations.RunPython(replace_morgues, migrations.RunPython.noop),
    ]
