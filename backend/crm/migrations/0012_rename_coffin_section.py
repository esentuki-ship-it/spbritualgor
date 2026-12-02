from django.db import migrations


def rename_coffin_section(apps, schema_editor):
    Section = apps.get_model("crm", "CatalogSection")
    section = Section.objects.filter(name="Гробы деревянные").first()
    if section is None:
        return
    if Section.objects.filter(name="Гробы").exclude(pk=section.pk).exists():
        return
    section.name = "Гробы"
    section.save(update_fields=["name"])


class Migration(migrations.Migration):
    dependencies = [
        ("crm", "0011_coffin_groups"),
    ]

    operations = [
        migrations.RunPython(rename_coffin_section, migrations.RunPython.noop),
    ]
