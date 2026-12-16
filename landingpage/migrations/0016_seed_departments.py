from django.db import migrations

# slug, name_en, name_ar, main description en, main description ar, icon, accent
# The first three come from the design reference. Arabic text is a DRAFT and needs native review.
CARDS = [
    ('urgent-care-observation', 'Urgent care & observation', 'الرعاية العاجلة والمراقبة',
     'Walk-in assessment for urgent concerns and observation services.',
     'تقييم فوري للحالات العاجلة وخدمات المراقبة الطبية.', 'heart', 'green'),
    ('pharmacy-opticals', 'Pharmacy & opticals', 'الصيدلية والبصريات',
     'Medication and optical services during the same visit.',
     'خدمات الأدوية والبصريات خلال الزيارة نفسها.', 'sparkle', 'blue'),
    ('laboratory-checkups', 'Laboratory & checkups', 'المختبر والفحوصات الدورية',
     'In-house lab testing and health checkup packages.',
     'فحوصات مخبرية داخل العيادة وباقات الفحص الصحي.', 'person-hand', 'orange'),
    ('general-medicine', 'General Medicine', 'الطب العام',
     'Everyday consultations and treatment for common illnesses from our general physicians.',
     'استشارات وعلاج يومي للأمراض الشائعة مع أطبائنا العامين.', 'stethoscope', ''),
    ('internal-medicine', 'Internal Medicine', 'الباطنية',
     'Diagnosis and care for adult conditions such as diabetes, blood pressure and heart health.',
     'تشخيص ورعاية أمراض البالغين مثل السكري وضغط الدم وصحة القلب.', 'heart', ''),
    ('family-medicine', 'Family Medicine', 'طب الأسرة',
     'Continuing care for every age in the family, from check-ups to preventive advice.',
     'رعاية متواصلة لجميع أفراد الأسرة، من الفحوصات إلى النصائح الوقائية.', 'person-hand', ''),
    ('dental-health', 'Dental Health', 'صحة الأسنان',
     'Dental check-ups, cleaning, fillings and treatment for the whole family.',
     'فحص الأسنان وتنظيفها وحشواتها وعلاجها لجميع أفراد الأسرة.', 'tooth', ''),
    ('obstetrics-gynecology', 'Obstetrics & Gynecology', 'النساء والولادة',
     "Women's health, pregnancy follow-up and gynecology consultations.",
     'صحة المرأة ومتابعة الحمل واستشارات أمراض النساء.', 'pregnancy', ''),
    ('orthopedic', 'Orthopedic', 'العظام',
     'Care for bone, joint and muscle problems, injuries and mobility.',
     'رعاية مشاكل العظام والمفاصل والعضلات والإصابات والحركة.', 'xray', ''),
    ('general-surgery', 'General Surgery', 'الجراحة العامة',
     'Surgical consultation and minor procedures with follow-up care.',
     'استشارات جراحية وإجراءات بسيطة مع المتابعة.', 'certificate', ''),
    ('pediatrics', 'Pediatrics', 'طب الأطفال',
     'Child health care, vaccinations and growth check-ups.',
     'رعاية صحة الطفل والتطعيمات ومتابعة النمو.', 'baby', ''),
    ('dermatology', 'Dermatology', 'الجلدية',
     'Skin, hair and nail conditions assessed and treated by specialists.',
     'تقييم وعلاج أمراض الجلد والشعر والأظافر على يد متخصصين.', 'skin', ''),
]
REFERENCE = {'urgent-care-observation', 'pharmacy-opticals', 'laboratory-checkups'}


def seed(apps, schema_editor):
    Department = apps.get_model('landingpage', 'Department')
    if Department.objects.filter(show_in_services=True).exclude(main_description_en='').exists():
        return                                    # already curated in the admin
    existing = {d.slug: d for d in Department.objects.all()}
    # Cards are the only departments shown on the home page cards; the others stay Doctors-only.
    Department.objects.update(show_in_services=False)
    for d in existing.values():                   # the three reference cards go first
        if d.slug not in REFERENCE:
            d.sort_order += len(REFERENCE)
            d.save(update_fields=['sort_order'])
    extra = max([d.sort_order for d in existing.values()] + [len(REFERENCE)])
    for slug, en, ar, text_en, text_ar, icon, accent in CARDS:
        dept = existing.get(slug) or Department.objects.filter(name_en=en).first()
        if dept is None:
            if slug in REFERENCE:
                order = [s for s, *_ in CARDS].index(slug) + 1
            else:
                extra += 1
                order = extra
            dept = Department(name_en=en, name_ar=ar, slug=slug, sort_order=order)
        elif slug in REFERENCE:
            dept.sort_order = [s for s, *_ in CARDS].index(slug) + 1
        if not dept.name_ar:
            dept.name_ar = ar
        dept.main_description_en, dept.main_description_ar = text_en, text_ar
        dept.icon, dept.accent, dept.show_in_services = icon, accent, True
        dept.save()


class Migration(migrations.Migration):
    dependencies = [('landingpage', '0015_departments_schema')]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
