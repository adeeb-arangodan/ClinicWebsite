from django.db import migrations

# name_en, name_ar (draft transliterations), department en, department ar, slug
DOCTORS = [
    ('Sayed Nadeem', 'سيد نديم', 'Senior Medicine Specialist', 'أخصائي أول الطب', 'sayed-nadeem'),
    ('Fathima Buhari', 'فاطمة بخاري', 'General Physician', 'طبيب عام', 'fathima-buhari'),
    ('Emtithal', 'امتثال', 'Pathologist', 'أخصائي علم الأمراض', 'emtithal'),
    ('Kamran Siddiqui', 'كامران صديقي', 'General Medicine', 'الطب العام', 'kamran-siddiqui'),
]


def add(apps, schema_editor):
    Department = apps.get_model('landingpage', 'Department')
    Doctor = apps.get_model('landingpage', 'Doctor')
    for en, ar, dept_en, dept_ar, slug in DOCTORS:
        if Doctor.objects.filter(slug=slug).exists():
            continue
        dept = Department.objects.filter(name_en=dept_en).first()
        if dept is None:
            dept = Department.objects.create(
                name_en=dept_en, name_ar=dept_ar, sort_order=Department.objects.count() + 1,
                slug=dept_en.lower().replace(' & ', '-').replace(' ', '-'))
        Doctor.objects.create(name_en=en, name_ar=ar, slug=slug, department=dept,
                              sort_order=Doctor.objects.count() + 1, is_published=True)


class Migration(migrations.Migration):
    dependencies = [('landingpage', '0008_seed_doctors')]
    operations = [migrations.RunPython(add, migrations.RunPython.noop)]
