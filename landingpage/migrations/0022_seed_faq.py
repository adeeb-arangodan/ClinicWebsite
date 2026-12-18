from django.db import migrations

# (English question, Arabic question, English answer, Arabic answer, active).
# The Arabic text is a draft for native review. Items without an answer stay inactive until the clinic writes it.
ITEMS = [
    ('Do I need an appointment?', 'هل أحتاج إلى موعد؟',
     'Walk-ins are welcome during opening hours. For a specific doctor, please confirm availability on WhatsApp first.',
     'نستقبل المراجعين بدون موعد خلال ساعات العمل. وإذا كنت تريد طبيباً محدداً، يرجى التأكد من توفره عبر واتساب أولاً.', True),
    ('What should I bring for an Iqama medical?', 'ماذا أحضر معي للفحص الطبي للإقامة؟', '', '', False),
    ('How long does a medical certificate take?', 'كم تستغرق الشهادة الطبية؟', '', '', False),
    ('Do you accept insurance?', 'هل تقبلون التأمين الطبي؟',
     'Yes, we work with a number of insurance providers. See the Insurance section on this page, then contact the clinic by phone or WhatsApp to confirm that your plan and the service you need are covered.',
     'نعم، نتعامل مع عدد من شركات التأمين. راجع قسم التأمين في هذه الصفحة، ثم تواصل مع العيادة عبر الهاتف أو واتساب للتأكد من أن وثيقتك والخدمة المطلوبة مشمولتان.', True),
    ('Where is the clinic located?', 'أين تقع العيادة؟',
     'Safa Makkah Polyclinic 2 is in Riyadh. Open the map and directions in the Contact section at the bottom of this page to find us.',
     'تقع عيادات صفا مكة 2 في مدينة الرياض. افتح الخريطة والاتجاهات في قسم التواصل أسفل هذه الصفحة للوصول إلينا.', True),
    ('How do I receive my lab report?', 'كيف أستلم تقرير المختبر؟', '', '', False),
]


def seed(apps, schema_editor):
    Item = apps.get_model('landingpage', 'FaqItem')
    for order, (q_en, q_ar, a_en, a_ar, active) in enumerate(ITEMS, start=1):
        Item.objects.get_or_create(question_en=q_en, defaults={
            'question_ar': q_ar, 'answer_en': a_en, 'answer_ar': a_ar, 'sort_order': order, 'is_active': active})


class Migration(migrations.Migration):
    dependencies = [('landingpage', '0021_faq_schema')]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
