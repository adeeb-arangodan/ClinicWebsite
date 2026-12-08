from datetime import date, time

from django.db import migrations

DEPARTMENTS = [
    ('General Medicine', 'الطب العام'),
    ('Internal Medicine', 'الباطنية'),
    ('Family Medicine', 'طب الأسرة'),
    ('Dental Health', 'صحة الأسنان'),
    ('Obstetrics & Gynecology', 'النساء والتوليد'),
    ('Orthopedic', 'العظام'),
    ('General Surgery', 'الجراحة العامة'),
]
# name_en, name_ar (draft transliterations), department, slug
DOCTORS = [
    ('Mohammed Kamal', 'محمد كمال', 'General Medicine', 'mohammed-kamal'),
    ('Mohammed Salim Khan', 'محمد سليم خان', 'Dental Health', 'mohammed-salim-khan'),
    ('Regi Kurian', 'ريجي كوريان', 'General Surgery', 'regi-kurian'),
    ('Sajith Mohanan', 'ساجيث موهانان', 'Dental Health', 'sajith-mohanan'),
]
SAT, SUN, MON, TUE, WED, THU, FRI = 5, 6, 0, 1, 2, 3, 4


def seed(apps, schema_editor):
    Department = apps.get_model('landingpage', 'Department')
    Doctor = apps.get_model('landingpage', 'Doctor')
    Slot = apps.get_model('landingpage', 'DoctorScheduleSlot')
    Period = apps.get_model('landingpage', 'SchedulePeriod')
    Override = apps.get_model('landingpage', 'ScheduleOverride')
    Settings = apps.get_model('landingpage', 'DoctorsSettings')
    if Doctor.objects.exists() or Department.objects.exists():
        return

    Settings.objects.get_or_create(pk=1)
    depts = {}
    for order, (en, ar) in enumerate(DEPARTMENTS, start=1):
        slug = en.lower().replace(' & ', '-').replace(' ', '-')
        depts[en] = Department.objects.create(name_en=en, name_ar=ar, slug=slug, sort_order=order)
    docs = {}
    for order, (en, ar, dept, slug) in enumerate(DOCTORS, start=1):
        docs[slug] = Doctor.objects.create(
            name_en=en, name_ar=ar, slug=slug, department=depts[dept], sort_order=order, is_published=True)

    def working(doctor, days, start, end, period=None, order=0):
        for day in days:
            Slot.objects.create(doctor=doctor, period=period, weekday=day, slot_type='working',
                                start_time=start, end_time=end, sort_order=order)

    def off(doctor, day, note_en='', note_ar='', period=None):
        Slot.objects.create(doctor=doctor, period=period, weekday=day, slot_type='off',
                            note_en=note_en, note_ar=note_ar)

    kamal = docs['mohammed-kamal']
    working(kamal, (SAT, SUN, MON), time(9), time(13), order=1)
    working(kamal, (SAT, SUN, MON), time(17), time(21), order=2)
    working(kamal, (TUE, WED, THU), time(9), time(13), order=1)
    off(kamal, FRI, 'Weekly off', 'إجازة أسبوعية')

    khan = docs['mohammed-salim-khan']
    working(khan, (SAT, SUN, MON, TUE, WED, THU), time(16), time(21))
    ramadan = Period.objects.create(name_en='Ramadan (placeholder dates)', name_ar='رمضان (تواريخ مؤقتة)',
                                    date_from=date(2027, 2, 8), date_to=date(2027, 3, 9), is_active=True)
    working(khan, (SAT, SUN, MON, TUE, WED, THU), time(22), time(2), period=ramadan)
    off(khan, FRI, '', '', period=ramadan)

    leave = Override.objects.create(date_from=date(2026, 12, 10), date_to=date(2026, 12, 20), mode='off',
                                    note_en='On leave until 20 Dec', note_ar='في إجازة حتى ٢٠ ديسمبر')
    leave.doctors.add(docs['regi-kurian'])


class Migration(migrations.Migration):
    dependencies = [('landingpage', '0007_doctors_schema')]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
