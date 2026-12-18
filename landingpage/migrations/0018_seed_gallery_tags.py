from django.db import migrations

# (slug, English, Arabic). The Arabic names are drafts and need a native speaker's review.
TAGS = [
    ('clinic-environment', 'Clinic environment', 'بيئة العيادة'),
    ('reception', 'Reception', 'الاستقبال'),
    ('waiting-area', 'Waiting area', 'منطقة الانتظار'),
    ('consultation-room', 'Consultation room', 'غرفة الاستشارة'),
    ('laboratory', 'Laboratory', 'المختبر'),
    ('pharmacy', 'Pharmacy', 'الصيدلية'),
    ('opticals', 'Opticals', 'البصريات'),
    ('dental-clinic', 'Dental clinic', 'عيادة الأسنان'),
    ('treatment-room', 'Treatment room', 'غرفة العلاج'),
    ('building-exterior', 'Building exterior', 'مبنى العيادة من الخارج'),
]


def seed(apps, schema_editor):
    Tag = apps.get_model('landingpage', 'ClinicPhotoTag')
    for order, (slug, en, ar) in enumerate(TAGS, start=1):
        Tag.objects.get_or_create(slug=slug, defaults={'name_en': en, 'name_ar': ar, 'sort_order': order})


class Migration(migrations.Migration):
    dependencies = [('landingpage', '0017_gallery_schema')]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
