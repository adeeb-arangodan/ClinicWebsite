import json
from datetime import date
from types import SimpleNamespace

from django.conf import settings
from django.shortcuts import render

from .doctors import get_doctors_section
from .insurance import get_insurance_section
from .departments import get_departments_section
from .gallery import get_gallery_section
from .reviews import get_reviews_section
from .packages import get_packages_section
from .infostrip import get_info_slots
from .models import PageSeo
from .serviceenquiry import get_service_section

# Single source of truth for NAP and content (carousel slides and page SEO live in the database).
# All values are TODO placeholders
# until the open questions in the spec (section 13) are answered.
SITE = {
    'name': 'Safa Makkah Polyclinic 2',
    'brand_name': 'Safa Makkah Polyclinic - 2',
    'city': 'Riyadh',
    'country': 'Saudi Arabia',
    'country_code': 'SA',
    'street': 'TODO Street Address',
    'region': 'Riyadh Province',
    'postal_code': '00000',
    'phone': '+966 56 633 1262',
    'phone_href': '+966566331262',
    'email': 'info@example.com',
    'geo': {'lat': '24.7136', 'lng': '46.6753'},  # TODO: placeholder (Riyadh centre); use the exact clinic location
    'hours': [
        {'label': 'Saturday - Thursday', 'text': '9:00 AM - 11:00 PM',
         'days': ['Saturday', 'Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday'],
         'opens': '09:00', 'closes': '23:00'},
        {'label': 'Friday', 'text': '4:00 PM - 11:00 PM',
         'days': ['Friday'], 'opens': '16:00', 'closes': '23:00'},
    ],
    'gbp_url': 'https://www.google.com/maps?cid=TODO',
    'map_embed_url': 'https://www.google.com/maps?q=24.7136,46.6753&output=embed',
    'directions_url': 'https://www.google.com/maps/dir/?api=1&destination=24.7136,46.6753',
    'social': [
        {'name': 'Facebook', 'url': '#'},
        {'name': 'Instagram', 'url': '#'},
        {'name': 'X (Twitter)', 'url': '#'},
    ],
    'faq': [
        {'q': 'What are the clinic opening hours?', 'a': 'TODO: Safa Makkah Polyclinic 2 is open Saturday to Thursday and on Friday evenings. Confirm the exact hours in the footer and contact section before publishing.'},
        {'q': 'Do I need an appointment to see a doctor?', 'a': 'TODO: explain whether walk-ins are accepted and how patients can book by phone.'},
        {'q': 'Which insurance providers do you accept?', 'a': 'TODO: list accepted insurers and explain how claims and pre-approvals work at the clinic.'},
        {'q': 'Where is the clinic located in Riyadh?', 'a': 'TODO: describe the location, nearby landmarks and parking so patients can find the clinic easily.'},
        {'q': 'Do you offer health check-up packages?', 'a': 'TODO: describe the available packages, what each includes and how long results take.'},
        {'q': 'Are Arabic and English speaking doctors available?', 'a': 'TODO: list the languages spoken by the medical team.'},
    ],
}

PAGE = {
    'title': 'Polyclinic in Riyadh | Safa Makkah Polyclinic 2',
    'description': 'Safa Makkah Polyclinic 2: doctors, dental, pediatrics and health check-ups in Riyadh. Insurance accepted. Call or visit us today.',
    'h1': 'Safa Makkah Polyclinic 2: trusted polyclinic and family doctors in Riyadh',
}


def _jsonld(data):
    # Escape "</" so the payload can never close the script tag.
    return json.dumps(data, ensure_ascii=False, indent=2).replace('</', '<\\/')


def _build_jsonld(base_url, doctors=()):
    s = SITE
    clinic = {
        '@context': 'https://schema.org',
        '@type': ['MedicalClinic', 'LocalBusiness'],
        '@id': f'{base_url}/#clinic',
        'name': s['name'],
        'url': f'{base_url}/',
        'logo': f'{base_url}/static/img/logo/safa-makkah-polyclinic-2-logo.svg',
        'image': f'{base_url}/static/img/og/og-share-1200x630.jpg',
        'telephone': s['phone'],
        'address': {
            '@type': 'PostalAddress',
            'streetAddress': s['street'],
            'addressLocality': s['city'],
            'addressRegion': s['region'],
            'postalCode': s['postal_code'],
            'addressCountry': s['country_code'],
        },
        'geo': {'@type': 'GeoCoordinates', 'latitude': s['geo']['lat'], 'longitude': s['geo']['lng']},
        'openingHoursSpecification': [
            {'@type': 'OpeningHoursSpecification', 'dayOfWeek': h['days'], 'opens': h['opens'], 'closes': h['closes']}
            for h in s['hours']
        ],
        'areaServed': s['city'],
        'medicalSpecialty': list(dict.fromkeys(d['specialty'] for d in doctors)),
        'sameAs': [s['gbp_url']] + [x['url'] for x in s['social'] if x['url'] != '#'],
    }
    physicians = [
        {
            '@context': 'https://schema.org',
            '@type': 'Physician',
            'name': d['name'],
            'medicalSpecialty': d['specialty'],
            'worksFor': {'@id': f'{base_url}/#clinic'},
            **({'image': f"{base_url}{d['photo']}"} if d['photo'] else {}),
        }
        for d in doctors
    ]
    faq = {
        '@context': 'https://schema.org',
        '@type': 'FAQPage',
        'mainEntity': [
            {'@type': 'Question', 'name': f['q'], 'acceptedAnswer': {'@type': 'Answer', 'text': f['a']}}
            for f in s['faq']
        ],
    }
    return [_jsonld(clinic)] + [_jsonld(p) for p in physicians] + [_jsonld(faq)]


UI = {
    'en': {
        'brand_name': SITE['brand_name'],
        'logo_alt': f"{SITE['name']} logo",
        'skip': 'Skip to main content',
        'nav_label': 'Main',
        'toggle_nav': 'Toggle navigation',
        'home': 'Home', 'doctors': 'Doctors', 'insurance': 'Insurance',
        'packages': 'Packages', 'services': 'Services', 'contact': 'Contact',
        'book': 'Book / Enquire',
        'carousel_label': 'Featured services',
        'slide_n': 'Slide',
        'prev': 'Previous slide', 'next': 'Next slide',
        'back_to_top': 'Back to top',
        'strip_label': 'Clinic information',
        'strip_headings': {'packages': 'Offer Packages', 'hours': 'Opening hours', 'location': 'Location',
                           'phone': 'Call our clinic', 'whatsapp': 'WhatsApp us', 'email': 'Email'},
        'view_packages': 'View packages →',
        'pause': 'Pause', 'play': 'Play',
        'wa_message': 'Hello, I would like to enquire about {service}.',
        'opens_whatsapp': 'opens WhatsApp in a new tab',
        'service_heading': 'Choose your service',
        'service_subtitle': 'Choose a service and start a WhatsApp enquiry in seconds.',
        'service_badge': 'Quick enquiry',
        'doctors_eyebrow': 'Our medical team',
        'doctors_heading': 'Meet your doctors.',
        'doctors_subtitle': 'Find a doctor by speciality and contact us to confirm their availability.',
        'doctors_filter_label': 'Departments',
        'all': 'All',
        'on_duty': 'On duty today',
        'schedule_label': "Today's schedule",
        'schedule_disclaimer': 'Schedule may change subject to emergency situations. Please check by enquiry.',
        'off_today': 'Off today',
        'not_scheduled': 'Not scheduled today',
        'unknown_schedule': 'Please confirm with clinic',
        'overnight': '(+1 day)',
        'doctor_enquire': 'Enquire',
        'doctor_details': 'More details',
        'view_all': 'View all',
        'show_less': 'Show less',
        'doctors_empty': 'No doctors match your filters.',
        'clear_filters': 'Clear filters',
        'doctors_count': 'Showing {n} doctors',
        'doctors_prev': 'Previous doctors',
        'doctors_next': 'Next doctors',
        'doctor_wa_message': 'Hello, I would like to enquire about an appointment with Dr. {doctor} ({department}).',
        'insurance_eyebrow': 'Insurance information',
        'insurance_heading': 'Planning to use your insurance?',
        'insurance_body': 'Contact us before your visit to confirm whether your insurance provider and the required service are covered.',
        'insurance_whatsapp_btn': 'Enquire on WhatsApp',
        'insurance_call_btn': 'Call',
        'insurance_strip_label': 'Accepted insurance providers',
        'insurance_pause': 'Pause moving list',
        'insurance_play': 'Play moving list',
        'insurance_view_all': 'View all insurers',
        'insurance_logo_alt': '{name} insurance logo',
        'insurance_wa_message': 'Hello, I would like to check whether my insurance provider and the required service are covered.',
        'dp_eyebrow': 'What we offer',
        'dp_heading': 'Our Medical Services',
        'dp_subtitle': 'From everyday consultations to medical certificates, diagnostic services and pharmacy support, Safa Makkah Polyclinic 2 in Riyadh makes your visit simpler.',
        'dp_more': 'More details',
        'dp_more_aria': 'More details about {name}',
        'dp_view_all': 'View all',
        'dp_show_less': 'Show less',
        'dp_slider_label': 'Our medical services',
        'dp_prev': 'Previous services',
        'dp_next': 'Next services',
        'dp_position': 'Showing services {from} to {to} of {total}',
        'gl_eyebrow': 'Your clinic experience',
        'gl_heading': 'A welcoming space for care.',
        'gl_subtitle': 'Take a look inside Safa Makkah Polyclinic 2 in Riyadh: a calm reception, a modern laboratory and a pharmacy under one roof.',
        'gl_slider_label': 'Clinic photos',
        'gl_view_all': 'View all photos',
        'gl_show_less': 'Show less',
        'gl_prev': 'Previous photos',
        'gl_next': 'Next photos',
        'gl_position': 'Showing photos {from} to {to} of {total}',
        'rv_eyebrow': 'Patient reviews',
        'rv_heading': 'What patients say',
        'rv_summary': '{rating} out of 5 \u00b7 {count} Google reviews',
        'rv_summary_one': '{rating} out of 5 \u00b7 1 Google review',
        'rv_stars_label': 'Rated {n} out of 5',
        'rv_read_google': 'Read our Google reviews',
        'rv_write': 'Write a review',
        'rv_new_tab': '(opens in a new tab)',
        'rv_view_all': 'View all reviews',
        'rv_show_less': 'Show less',
        'rv_slider_label': 'Patient reviews',
        'rv_prev': 'Previous reviews',
        'rv_next': 'Next reviews',
        'rv_position': 'Showing reviews {from} to {to} of {total}',
        'pk_eyebrow': 'Health checkup packages',
        'pk_heading': 'Make time for your health.',
        'pk_subtitle': 'Choose a package, then ask our team to confirm what it includes and when to visit.',
        'pk_view': 'View', 'pk_navigate': 'More details', 'pk_enquire': 'Enquire',
        'pk_view_all': 'View all', 'pk_show_less': 'Show less',
        'pk_more_tests': '+{n} more tests',
        'pk_price_confirm': 'Price: confirm with clinic',
        'pk_save': 'Save {pct}%',
        'pk_offer_ends': 'Offer ends {date}',
        'pk_original_price': 'Original price', 'pk_offer_price': 'Offer price',
        'pk_currency_fmt': 'SAR {amount}',
        'pk_slider_label': 'Health checkup packages',
        'pk_prev': 'Previous packages', 'pk_next': 'Next packages',
        'pk_position': 'Showing packages {from} to {to} of {total}',
        'pk_view_aria': 'View {title}', 'pk_navigate_aria': 'More details about {title}',
        'pk_enquire_aria': 'Enquire about {title}',
        'pk_opens_whatsapp': '(opens WhatsApp)',
        'pk_modal_close': 'Close', 'pk_modal_label': 'Package details: {title}',
        'pk_wa_message': 'Hello, I would like to enquire about the {package} package.',
        'pk_wa_message_priced': 'Hello, I would like to enquire about the {package} package (offer price {offer_price}, regular price {actual_price}).',
        'weekdays': ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'],
        'toggle_text': 'العربية', 'toggle_aria': 'Switch to Arabic',
        'toggle_lang': 'ar',
    },
    'ar': {
        'brand_name': 'شركة عيادات صفا مكه-٢',
        'logo_alt': 'شركة عيادات صفا مكه-٢',
        'skip': 'انتقل إلى المحتوى الرئيسي',
        'nav_label': 'القائمة الرئيسية',
        'toggle_nav': 'تبديل القائمة',
        'home': 'الرئيسية', 'doctors': 'الأطباء', 'insurance': 'التأمين',
        'packages': 'العروض', 'services': 'الخدمات', 'contact': 'تواصل-معنا',
        'book': 'احجز / استفسر',
        'carousel_label': 'الخدمات المميزة',
        'slide_n': 'الشريحة',
        'prev': 'الشريحة السابقة', 'next': 'الشريحة التالية',
        'back_to_top': 'العودة للأعلى',
        'strip_label': 'معلومات العيادة',
        'strip_headings': {'packages': 'باقات العروض', 'hours': 'ساعات العمل', 'location': 'الموقع',
                           'phone': 'اتصل بالعيادة', 'whatsapp': 'راسلنا على واتساب', 'email': 'البريد الإلكتروني'},
        'view_packages': 'تصفح الباقات ←',
        'pause': 'إيقاف مؤقت', 'play': 'تشغيل',
        'wa_message': 'مرحباً، أود الاستفسار عن {service}.',
        'opens_whatsapp': 'يفتح واتساب في علامة تبويب جديدة',
        'service_heading': 'اختر خدمتك',
        'service_subtitle': 'اختر الخدمة وابدأ استفسارك عبر واتساب في ثوانٍ.',
        'service_badge': 'استفسار سريع',
        'doctors_eyebrow': 'فريقنا الطبي',
        'doctors_heading': 'تعرّف على أطبائنا.',
        'doctors_subtitle': 'ابحث عن طبيب حسب التخصص وتواصل معنا لتأكيد مواعيده.',
        'doctors_filter_label': 'الأقسام',
        'all': 'الكل',
        'on_duty': 'المناوبون اليوم',
        'schedule_label': 'جدول اليوم',
        'schedule_disclaimer': 'قد يتغير الجدول بسبب الحالات الطارئة. يرجى التأكد عبر الاستفسار.',
        'off_today': 'إجازة اليوم',
        'not_scheduled': 'غير مجدول اليوم',
        'unknown_schedule': 'يرجى التأكد من العيادة',
        'overnight': '(+١ يوم)',
        'doctor_enquire': 'استفسر',
        'doctor_details': 'المزيد من التفاصيل',
        'view_all': 'عرض الكل',
        'show_less': 'عرض أقل',
        'doctors_empty': 'لا يوجد أطباء مطابقون.',
        'clear_filters': 'مسح التصفية',
        'doctors_count': 'عرض {n} أطباء',
        'doctors_prev': 'الأطباء السابقون',
        'doctors_next': 'الأطباء التاليون',
        'doctor_wa_message': 'مرحباً، أود الاستفسار عن موعد مع د. {doctor} ({department}).',
        'insurance_eyebrow': 'معلومات التأمين',
        'insurance_heading': 'هل تخطط لاستخدام تأمينك؟',
        'insurance_body': 'تواصل معنا قبل زيارتك للتأكد مما إذا كانت شركة التأمين الخاصة بك والخدمة المطلوبة مشمولة.',
        'insurance_whatsapp_btn': 'استفسر عبر واتساب',
        'insurance_call_btn': 'اتصل',
        'insurance_strip_label': 'شركات التأمين المقبولة',
        'insurance_pause': 'إيقاف الحركة',
        'insurance_play': 'تشغيل الحركة',
        'insurance_view_all': 'عرض كل الشركات',
        'insurance_logo_alt': 'شعار تأمين {name}',
        'insurance_wa_message': 'مرحباً، أود التحقق مما إذا كانت شركة التأمين الخاصة بي والخدمة المطلوبة مشمولة.',
        'dp_eyebrow': 'ما نقدمه',
        'dp_heading': 'خدماتنا الطبية',
        'dp_subtitle': 'من الاستشارات اليومية إلى الشهادات الطبية والخدمات التشخيصية والصيدلية، تجعل عيادات صفا مكة 2 في الرياض زيارتك أسهل.',
        'dp_more': 'مزيد من التفاصيل',
        'dp_more_aria': 'مزيد من التفاصيل عن {name}',
        'dp_view_all': 'عرض الكل',
        'dp_show_less': 'عرض أقل',
        'dp_slider_label': 'خدماتنا الطبية',
        'dp_prev': 'الخدمات السابقة',
        'dp_next': 'الخدمات التالية',
        'dp_position': 'عرض الخدمات {from} إلى {to} من {total}',
        'gl_eyebrow': 'تجربتك في العيادة',
        'gl_heading': 'مساحة مرحّبة للرعاية.',
        'gl_subtitle': 'ألقِ نظرة داخل عيادات صفا مكة 2 في الرياض: استقبال هادئ ومختبر حديث وصيدلية تحت سقف واحد.',
        'gl_slider_label': 'صور العيادة',
        'gl_view_all': 'عرض كل الصور',
        'gl_show_less': 'عرض أقل',
        'gl_prev': 'الصور السابقة',
        'gl_next': 'الصور التالية',
        'gl_position': 'عرض الصور {from} إلى {to} من {total}',
        'rv_eyebrow': 'آراء المرضى',
        'rv_heading': 'ماذا يقول مرضانا',
        'rv_summary': '{rating} من 5 \u00b7 {count} تقييم على Google',
        'rv_summary_one': '{rating} من 5 \u00b7 تقييم واحد على Google',
        'rv_stars_label': 'التقييم {n} من 5',
        'rv_read_google': 'اقرأ تقييماتنا على Google',
        'rv_write': 'اكتب تقييماً',
        'rv_new_tab': '(يفتح في علامة تبويب جديدة)',
        'rv_view_all': 'عرض كل التقييمات',
        'rv_show_less': 'عرض أقل',
        'rv_slider_label': 'آراء المرضى',
        'rv_prev': 'التقييمات السابقة',
        'rv_next': 'التقييمات التالية',
        'rv_position': 'عرض التقييمات {from} إلى {to} من {total}',
        'pk_eyebrow': 'باقات الفحص الصحي',
        'pk_heading': 'خصّص وقتاً لصحتك.',
        'pk_subtitle': 'اختر الباقة، ثم اسأل فريقنا للتأكد من محتوياتها وموعد الزيارة.',
        'pk_view': 'عرض', 'pk_navigate': 'مزيد من التفاصيل', 'pk_enquire': 'استفسر',
        'pk_view_all': 'عرض الكل', 'pk_show_less': 'عرض أقل',
        'pk_more_tests': '+{n} فحوصات أخرى',
        'pk_price_confirm': 'السعر: يرجى التأكد من العيادة',
        'pk_save': 'وفّر {pct}٪',
        'pk_offer_ends': 'ينتهي العرض {date}',
        'pk_original_price': 'السعر الأصلي', 'pk_offer_price': 'سعر العرض',
        'pk_currency_fmt': '{amount} ر.س',
        'pk_slider_label': 'باقات الفحص الصحي',
        'pk_prev': 'الباقات السابقة', 'pk_next': 'الباقات التالية',
        'pk_position': 'عرض الباقات {from} إلى {to} من {total}',
        'pk_view_aria': 'عرض {title}', 'pk_navigate_aria': 'مزيد من التفاصيل عن {title}',
        'pk_enquire_aria': 'استفسر عن {title}',
        'pk_opens_whatsapp': '(يفتح واتساب)',
        'pk_modal_close': 'إغلاق', 'pk_modal_label': 'تفاصيل الباقة: {title}',
        'pk_wa_message': 'مرحباً، أود الاستفسار عن باقة {package}.',
        'pk_wa_message_priced': 'مرحباً، أود الاستفسار عن باقة {package} (سعر العرض {offer_price}، السعر الأصلي {actual_price}).',
        'weekdays': ['الاثنين', 'الثلاثاء', 'الأربعاء', 'الخميس', 'الجمعة', 'السبت', 'الأحد'],
        'toggle_text': 'English', 'toggle_aria': 'Switch to English',
        'toggle_lang': 'en',
    },
}


def get_page_seo(key, lang='en'):
    """Return (SEO values, active slides) localised for `lang`.

    Arabic values fall back to English when blank. `home` falls back to PAGE if the row is missing.
    Slides are flattened to alt/desktop/mobile so templates do not branch on language.
    """
    row = PageSeo.objects.filter(key=key).first()
    if not row:
        return (PAGE if key == 'home' else {}), []
    ar = lang == 'ar'
    page = {
        'title': (ar and row.title_ar) or row.title,
        'description': (ar and row.description_ar) or row.description,
        'h1': (ar and row.h1_ar) or row.h1,
    }
    slides = []
    for s in row.slides.filter(is_active=True):
        use_ar = ar and s.desktop_image_ar and s.mobile_image_ar
        slides.append(SimpleNamespace(
            alt=(ar and s.alt_ar) or s.alt,
            desktop=s.desktop_ar if use_ar else s.desktop,
            mobile=s.mobile_ar if use_ar else s.mobile,
            arabic_art=bool(use_ar),
        ))
    return page, slides


def index(request, lang='en'):
    base_url = settings.SITE_DOMAIN.rstrip('/')
    page, slides = get_page_seo('home', lang)
    doctors_section = get_doctors_section(lang, UI[lang])
    context = {
        'site': SITE,
        'page': page,
        'slides': slides,
        'info_slots': get_info_slots(lang, UI[lang]),
        'service_section': get_service_section(lang, UI[lang]),
        'doctors_section': doctors_section,
        'insurance_section': get_insurance_section(lang, UI[lang]),
        'departments_section': get_departments_section(lang, UI[lang]),
        'gallery_section': get_gallery_section(lang, UI[lang]),
        'reviews_section': get_reviews_section(lang, UI[lang]),
        'packages_section': get_packages_section(lang, UI[lang]),
        'ui': UI[lang],
        'base_url': base_url,
        'url_en': f'{base_url}/',
        'url_ar': f'{base_url}/ar/',
        'canonical_url': f'{base_url}/ar/' if lang == 'ar' else f'{base_url}/',
        'toggle_href': '/' if lang == 'ar' else '/ar/',
        'lang': lang,
        'dir': 'rtl' if lang == 'ar' else 'ltr',
        'ga_id': settings.GA_MEASUREMENT_ID,
        'jsonld_blocks': _build_jsonld(base_url, (doctors_section or {}).get('jsonld', ())),
    }
    return render(request, 'index.html', context)


def robots_txt(request):
    base_url = settings.SITE_DOMAIN.rstrip('/')
    return render(request, 'robots.txt', {'base_url': base_url}, content_type='text/plain')


def sitemap_xml(request):
    base_url = settings.SITE_DOMAIN.rstrip('/')
    return render(request, 'sitemap.xml', {'base_url': base_url, 'lastmod': date.today().isoformat()},
                  content_type='application/xml')
