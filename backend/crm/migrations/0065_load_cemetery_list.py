from django.db import migrations


def replace_cemeteries(apps, schema_editor):
    from crm.cemetery_import import cemetery_rows, replace_cemetery_list

    replace_cemetery_list(
        apps.get_model("crm", "Place"),
        apps.get_model("crm", "Order"),
        apps.get_model("crm", "Appeal"),
        apps.get_model("crm", "Assignment"),
        cemetery_rows(),
    )


class Migration(migrations.Migration):

    dependencies = [
        ("crm", "0064_burial_place"),
    ]

    operations = [
        migrations.RunPython(replace_cemeteries, migrations.RunPython.noop),
    ]
