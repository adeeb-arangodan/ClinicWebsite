from django.db import migrations

# Insurance companies accepted by the clinic (through Globmed TPA, TCS TPA and GIG).
# Arabic names are drafts: have a native speaker check them in the admin.
PROVIDERS = [
    # Globmed TPA
    ('Arabia Insurance Cooperative Company', 'شركة أرابيا للتأمين التعاوني'),
    ('Salama Cooperative Insurance Company', 'شركة سلامة للتأمين التعاوني'),
    ('Saudi Enaya Cooperative Insurance Company', 'شركة عناية السعودية للتأمين التعاوني'),
    ('Al Jazira Takaful Ta\'awuni Company', 'شركة الجزيرة تكافل تعاوني'),
    ('Amana Cooperative Insurance Company', 'شركة أمانة للتأمين التعاوني'),
    ('Wala\'a Cooperative Insurance Company', 'شركة ولاء للتأمين التعاوني'),
    ('Mutakamela Insurance Company', 'شركة متكاملة للتأمين'),
    ('Orient Insurance Company', 'شركة أورينت للتأمين'),
    ('Al Etihad Cooperative Insurance Company', 'شركة الاتحاد للتأمين التعاوني'),
    # TCS TPA
    ('Allied Cooperative Insurance Group (ACIG)', 'مجموعة أسيج للتأمين التعاوني (ACIG)'),
    ('Gulf General Cooperative Insurance Company', 'شركة الخليج العامة للتأمين التعاوني'),
    ('Al Sagr Cooperative Insurance Company', 'شركة الصقر للتأمين التعاوني'),
    ('Trade Union Cooperative Insurance Company', 'شركة الاتحاد التجاري للتأمين التعاوني'),
    ('Buruj Cooperative Insurance Company', 'شركة بروج للتأمين التعاوني'),
    ('Arabian Shield Cooperative Insurance Company', 'شركة الدرع العربي للتأمين التعاوني'),
    ('United Cooperative Assurance Company (UCA)', 'الشركة المتحدة للتأمين التعاوني (UCA)'),
    ('Cigna Insurance Company', 'شركة سيجنا للتأمين'),
    # GIG
    ('Gulf Union Cooperative Insurance Company', 'شركة الاتحاد الخليجي للتأمين التعاوني'),
    ('Al Rajhi Takaful', 'الراجحي تكافل'),
    ('Medgulf (Mediterranean and Gulf Cooperative Insurance)', 'ميدغلف للتأمين'),
    ('Saudi Arabian Cooperative Insurance Company (SAICO)', 'شركة سايكو للتأمين التعاوني'),
    ('Malath Cooperative Insurance Company', 'شركة ملاذ للتأمين التعاوني'),
]


def seed(apps, schema_editor):
    Provider = apps.get_model('landingpage', 'InsuranceProvider')
    start = max(Provider.objects.values_list('sort_order', flat=True), default=0)
    for i, (en, ar) in enumerate(PROVIDERS, start=1):
        Provider.objects.get_or_create(name_en=en, defaults={'name_ar': ar, 'sort_order': start + i * 10, 'is_active': True})


def unseed(apps, schema_editor):
    apps.get_model('landingpage', 'InsuranceProvider').objects.filter(
        name_en__in=[en for en, _ in PROVIDERS], logo='').delete()


class Migration(migrations.Migration):
    dependencies = [('landingpage', '0027_infoslot_link_help')]
    operations = [migrations.RunPython(seed, unseed)]
