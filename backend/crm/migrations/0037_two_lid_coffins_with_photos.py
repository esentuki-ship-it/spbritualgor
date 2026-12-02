from django.db import migrations


KEEP = {
    "ФХ-2 Л": "/catalog/groby-dvukhkryshechnye/fh-2-l.jpg",
    "ДУБ-02": "/catalog/groby-dvukhkryshechnye/dub-02.jpg",
    "ФА-2": "/catalog/groby-dvukhkryshechnye/fa-2.jpg",
    "ФХ-2 С": "/catalog/groby-dvukhkryshechnye/fh-2-s.jpg",
    "ФО-2": "/catalog/groby-dvukhkryshechnye/fo-2.jpg",
    "ФВА-2 Б": "/catalog/groby-dvukhkryshechnye/fva-2-b.jpg",
    "ФВ-2СК": "/catalog/groby-dvukhkryshechnye/fv-2sk.jpg",
    "ФВА-2 Т": "/catalog/groby-dvukhkryshechnye/fva-2-t.jpg",
    "ФЧ-2 Т": "/catalog/groby-dvukhkryshechnye/fch-2-t.jpg",
    "ФВ-2СН": "/catalog/groby-dvukhkryshechnye/fv-2sn.jpg",
    "ФВ-2К": "/catalog/groby-dvukhkryshechnye/fv-2k.jpg",
    "ФВ-2": "/catalog/groby-dvukhkryshechnye/fv-2.jpg",
    "ФДЛ-2СГ/ТГ": "/catalog/groby-dvukhkryshechnye/fdl-2sg-tg.jpg",
    "ФПГР-8.2 С/Т": "/catalog/groby-dvukhkryshechnye/fpgr-8-2-s-t.jpg",
    "ФПГР-4.2 Т/С": "/catalog/groby-dvukhkryshechnye/fpgr-4-2-t-s.jpg",
    "ФЭ-2Т/С/В": "/catalog/groby-dvukhkryshechnye/fe-2t-s-v.jpg",
}


def keep_two_lid_coffins_with_photos(apps, schema_editor):
    Product = apps.get_model("crm", "Product")
    for product in Product.objects.filter(group__name="Гробы двухкрышечные"):
        image = KEEP.get(product.sku)
        if image:
            product.image = image
            product.is_hidden = False
        else:
            product.is_hidden = True
        product.save()


class Migration(migrations.Migration):

    dependencies = [
        ("crm", "0036_two_lid_coffins"),
    ]

    operations = [
        migrations.RunPython(keep_two_lid_coffins_with_photos, migrations.RunPython.noop),
    ]
