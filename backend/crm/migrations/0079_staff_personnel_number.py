from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("crm", "0078_rename_elite_and_author_wreaths"),
    ]

    operations = [
        migrations.AddField(
            model_name="staffprofile",
            name="personnel_number",
            field=models.CharField(blank=True, max_length=32, verbose_name="табельный номер"),
        ),
    ]
