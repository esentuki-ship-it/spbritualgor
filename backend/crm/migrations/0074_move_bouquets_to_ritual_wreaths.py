from django.db import migrations


def move_bouquets(apps, schema_editor):
    Section = apps.get_model("crm", "CatalogSection")
    Group = apps.get_model("crm", "CatalogGroup")
    Product = apps.get_model("crm", "Product")
    live = Section.objects.filter(name="Венки из живых цветов").first()
    ritual = Section.objects.filter(name="Венки ритуальные").first()
    if live is None or ritual is None:
        return
    group = Group.objects.filter(section=live, name="Букеты").first()
    if group is None:
        return
    group.section = ritual
    group.sort_order = 7
    group.save(update_fields=["section", "sort_order"])
    Product.objects.filter(group=group).update(section=ritual)


def return_bouquets(apps, schema_editor):
    Section = apps.get_model("crm", "CatalogSection")
    Group = apps.get_model("crm", "CatalogGroup")
    Product = apps.get_model("crm", "Product")
    live = Section.objects.filter(name="Венки из живых цветов").first()
    ritual = Section.objects.filter(name="Венки ритуальные").first()
    if live is None or ritual is None:
        return
    group = Group.objects.filter(section=ritual, name="Букеты").first()
    if group is None:
        return
    group.section = live
    group.sort_order = 3
    group.save(update_fields=["section", "sort_order"])
    Product.objects.filter(group=group).update(section=live)


class Migration(migrations.Migration):
    dependencies = [
        ("crm", "0073_grs_gap_catalog"),
    ]

    operations = [
        migrations.RunPython(move_bouquets, return_bouquets),
    ]
