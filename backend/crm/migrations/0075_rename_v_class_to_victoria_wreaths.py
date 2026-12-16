from django.db import migrations


def rename_v_class(apps, schema_editor):
    Section = apps.get_model("crm", "CatalogSection")
    Group = apps.get_model("crm", "CatalogGroup")
    section = Section.objects.filter(name="Венки ритуальные").first()
    if section is None:
        return
    group = Group.objects.filter(section=section, name="V-класс").first()
    if group is None:
        return
    group.name = "Венки Виктория"
    group.save(update_fields=["name"])


def restore_v_class(apps, schema_editor):
    Section = apps.get_model("crm", "CatalogSection")
    Group = apps.get_model("crm", "CatalogGroup")
    section = Section.objects.filter(name="Венки ритуальные").first()
    if section is None:
        return
    group = Group.objects.filter(section=section, name="Венки Виктория").first()
    if group is None:
        return
    group.name = "V-класс"
    group.save(update_fields=["name"])


class Migration(migrations.Migration):
    dependencies = [
        ("crm", "0074_move_bouquets_to_ritual_wreaths"),
    ]

    operations = [
        migrations.RunPython(rename_v_class, restore_v_class),
    ]
