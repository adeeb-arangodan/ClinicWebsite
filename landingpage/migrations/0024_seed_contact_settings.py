from django.db import migrations


def seed(apps, schema_editor):
    Settings = apps.get_model('landingpage', 'ContactSettings')
    # The Arabic text is a draft for native review. The map and directions links and the coordinates stay blank
    # until the owner supplies the real ones (the old placeholder coordinates were only the centre of Riyadh).
    Settings.objects.get_or_create(pk=1, defaults={
        'area_en': 'Batha, Riyadh',
        'area_ar': 'البطحاء، الرياض',
        'address_en': 'Near Batha Metro Station, opposite Bangladeshi Market, Batha, Riyadh, Saudi Arabia.',
        'address_ar': 'بالقرب من محطة مترو البطحاء، مقابل سوق البنغلاديش، البطحاء، الرياض، المملكة العربية السعودية.',
    })


class Migration(migrations.Migration):
    dependencies = [('landingpage', '0023_contact_schema')]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
