from django.db import migrations

# Arabic names are drafts: to be reviewed by a native speaker.
ITEMS = [
    ('Doctor Consultation', 'استشارة طبيب'),
    ('New Iqama', 'إقامة جديدة'),
    ('Renew Iqama', 'تجديد الإقامة'),
    ('Baladiya', 'البلدية'),
    ('Fitness certificate', 'شهادة اللياقة الطبية'),
    ('Family & children', 'الأسرة والأطفال'),
    ('School teachers', 'معلمو المدارس'),
    ('Outside Riyadh visa', 'تأشيرة خارج الرياض'),
    ('Malaysian visa', 'تأشيرة ماليزيا'),
]


def seed(apps, schema_editor):
    ClinicContact = apps.get_model('landingpage', 'ClinicContact')
    ServiceEnquiryItem = apps.get_model('landingpage', 'ServiceEnquiryItem')
    ClinicContact.objects.get_or_create(pk=1, defaults={
        'service_heading_en': 'Choose your service',
        'service_heading_ar': 'اختر خدمتك',
        'service_subtitle_en': 'Choose a service and start a WhatsApp enquiry in seconds.',
        'service_subtitle_ar': 'اختر الخدمة وابدأ استفسارك عبر واتساب في ثوانٍ.',
        'service_badge_en': 'Quick enquiry',
        'service_badge_ar': 'استفسار سريع',
    })
    if not ServiceEnquiryItem.objects.exists():
        ServiceEnquiryItem.objects.bulk_create([
            ServiceEnquiryItem(name_en=en, name_ar=ar, sort_order=i * 10)
            for i, (en, ar) in enumerate(ITEMS, start=1)
        ])


class Migration(migrations.Migration):
    dependencies = [('landingpage', '0003_clinic_contact_service_enquiry')]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
