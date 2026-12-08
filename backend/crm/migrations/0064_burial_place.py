import django.db.models.deletion
from django.db import migrations, models


def load_cemeteries(apps, schema_editor):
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
        ("crm", "0063_replace_morgue_list"),
    ]

    operations = [
        migrations.AddField(
            model_name="place",
            name="is_cemetery",
            field=models.BooleanField(default=False, verbose_name="место погребения"),
        ),
        migrations.AddField(
            model_name="appeal",
            name="burial_place",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="burial_appeals",
                to="crm.place",
                verbose_name="место погребения",
            ),
        ),
        migrations.AddField(
            model_name="order",
            name="burial_place",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="burial_orders",
                to="crm.place",
                verbose_name="место погребения",
            ),
        ),
        migrations.RunPython(load_cemeteries, migrations.RunPython.noop),
    ]
