from django.db import migrations, models


KEEP_IMAGES = {
    "ГШ-01": "/catalog/groby-obitye-tkanyu/gsh-01.jpg",
    "ГБ-13": "/catalog/groby-obitye-tkanyu/gb-13.jpg",
    "ГА-08/1": "/catalog/groby-obitye-tkanyu/ga-08-1.jpg",
}


def hide_fabric_coffins_without_photos(apps, schema_editor):
    Product = apps.get_model("crm", "Product")
    Section = apps.get_model("crm", "CatalogSection")
    Group = apps.get_model("crm", "CatalogGroup")
    section = Section.objects.filter(name="Гробы").first()
    if section is None:
        return
    group = Group.objects.filter(section=section, name="Гробы обитые тканью").order_by("id").first()
    if group is None:
        return
    for product in Product.objects.filter(group=group):
        image = KEEP_IMAGES.get(product.sku)
        if image:
            product.image = image
            product.is_hidden = False
        else:
            product.is_hidden = True
        product.save()
    if Product.objects.filter(group=group, name="Гроб сосновый", is_hidden=False).exists():
        return
    Product.objects.create(
        section=section,
        group=group,
        sku="",
        name="Гроб сосновый",
        image="/catalog/groby-obitye-tkanyu/sosna.jpg",
        default_price=None,
        options={},
        is_hidden=False,
        is_test=False,
        unit="",
    )


class Migration(migrations.Migration):

    dependencies = [
        ("crm", "0019_fabric_coffin_list"),
    ]

    operations = [
        migrations.AddField(
            model_name="product",
            name="is_hidden",
            field=models.BooleanField(default=False, verbose_name="скрыт в каталоге"),
        ),
        migrations.RunPython(hide_fabric_coffins_without_photos, migrations.RunPython.noop),
    ]
