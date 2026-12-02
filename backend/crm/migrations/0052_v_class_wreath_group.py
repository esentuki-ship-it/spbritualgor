from django.db import migrations


def add_v_class_wreath_group(apps, schema_editor):
    Section = apps.get_model("crm", "CatalogSection")
    Group = apps.get_model("crm", "CatalogGroup")
    section = Section.objects.filter(name="Венки ритуальные").first()
    if section is None:
        return
    Group.objects.get_or_create(
        section=section,
        name="V-класс",
        defaults={"sort_order": 3},
    )


class Migration(migrations.Migration):

    dependencies = [
        ("crm", "0051_staff_superadmin_role"),
    ]

    operations = [
        migrations.RunPython(add_v_class_wreath_group, migrations.RunPython.noop),
    ]
