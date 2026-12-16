from django.db import migrations


RENAMES = (
    ("Элитные венки", "Венки Элит"),
    ("Авторские венки", "Венки Авторские"),
)


def rename_groups(apps, schema_editor, pairs):
    Section = apps.get_model("crm", "CatalogSection")
    Group = apps.get_model("crm", "CatalogGroup")
    section = Section.objects.filter(name="Венки ритуальные").first()
    if section is None:
        return
    for old_name, new_name in pairs:
        group = Group.objects.filter(section=section, name=old_name).first()
        if group is None:
            continue
        group.name = new_name
        group.save(update_fields=["name"])


def rename_forward(apps, schema_editor):
    rename_groups(apps, schema_editor, RENAMES)


def rename_backward(apps, schema_editor):
    rename_groups(apps, schema_editor, tuple((new, old) for old, new in RENAMES))


class Migration(migrations.Migration):
    dependencies = [
        ("crm", "0077_oak_cross_tab"),
    ]

    operations = [
        migrations.RunPython(rename_forward, rename_backward),
    ]
