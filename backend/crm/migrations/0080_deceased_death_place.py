from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("crm", "0079_staff_personnel_number"),
    ]

    operations = [
        migrations.AddField(
            model_name="deceased",
            name="death_place",
            field=models.CharField(blank=True, max_length=300, verbose_name="место смерти"),
        ),
    ]
