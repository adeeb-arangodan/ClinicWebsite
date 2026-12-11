from django.db import migrations

# Inactive placeholders: nothing shows publicly until the clinic supplies real packages and activates them.
PLACEHOLDERS = [
    ('gold-checkup', 'Gold checkup', '[PLACEHOLDER] باقة الذهب'),
    ('platinum-checkup', 'Platinum checkup', '[PLACEHOLDER] الباقة البلاتينية'),
    ('liver-panel', 'Liver panel', '[PLACEHOLDER] فحص الكبد'),
    ('vitamin-panel', 'Vitamin panel', '[PLACEHOLDER] فحص الفيتامينات'),
    ('fatigue-panel', 'Fatigue panel', '[PLACEHOLDER] فحص الإرهاق'),
]


def seed(apps, schema_editor):
    HealthPackage = apps.get_model('landingpage', 'HealthPackage')
    for order, (slug, title_en, title_ar) in enumerate(PLACEHOLDERS, 1):
        HealthPackage.objects.get_or_create(slug=slug, defaults={
            'title_en': title_en, 'title_ar': title_ar,
            'subtitle_en': '[PLACEHOLDER] Short description', 'subtitle_ar': '[PLACEHOLDER] وصف مختصر',
            'is_active': False, 'sort_order': order,
        })


class Migration(migrations.Migration):
    dependencies = [('landingpage', '0013_packages_schema')]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
