import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("crm", "0049_pay_coverage"),
    ]

    operations = [
        migrations.AddField(
            model_name="appeal",
            name="morgue",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="morgue_appeals",
                to="crm.place",
                verbose_name="морг",
            ),
        ),
    ]
