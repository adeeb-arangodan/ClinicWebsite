import re
from datetime import date, datetime, time, timezone
from unittest import mock

from django.apps import apps
from django.core.cache import cache
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import DatabaseError
from django.test import TestCase
from django.urls import reverse

from .infostrip import arabic_digits, get_info_slots, tel_href
from .models import InfoSlot
from .doctors import get_doctors_section
from .schedule import schedule_date
from .models import (Department, Doctor, DoctorScheduleSlot, DoctorsSettings, ScheduleOverride, ScheduleOverrideSlot,
                     SchedulePeriod)
from .views import UI


def make_slots(**overrides):
    rows = {
        'packages': {},
        'hours': {'value': '6 AM - 11 PM, every day', 'value_ar': 'من 6 صباحًا إلى 11 مساءً'},
        'location': {'value': 'Riyadh'},
        'phone': {'value': '+966 56 633 1262'},
        'email': {'value': 'info@example.com'},
    }
    for order, (key, data) in enumerate(rows.items(), start=1):
        InfoSlot.objects.create(key=key, order=order, **{**data, **overrides.get(key, {})})


class InfoStripTests(TestCase):
    def setUp(self):
        cache.clear()
        make_slots()

    def test_slots_render_in_order_on_both_pages(self):
        for url in ('/', '/ar/'):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.content.decode().count('class="swiper-slide info-slot"'), 5)
        en = self.client.get('/').content.decode()
        order = [en.index(t) for t in ('Offer Packages', 'Opening hours', 'Location', 'Call our clinic', 'Email')]
        self.assertEqual(order, sorted(order))

    def test_disabled_slot_is_absent(self):
        InfoSlot.objects.filter(key='email').update(is_enabled=False)
        cache.clear()
        html = self.client.get('/').content.decode()
        self.assertEqual(html.count('class="swiper-slide info-slot"'), 4)
        self.assertNotIn('mailto:', html)

    def test_no_slots_still_renders(self):
        InfoSlot.objects.all().delete()
        response = self.client.get('/')
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'info-swiper')

    def test_swiper_assets_only_when_slots_exist(self):
        self.assertContains(self.client.get('/'), 'swiper-bundle.min.js')
        InfoSlot.objects.all().delete()
        self.assertNotContains(self.client.get('/'), 'swiper-bundle')

    def test_phone_and_email_links(self):
        html = self.client.get('/').content.decode()
        self.assertIn('href="tel:+966566331262"', html)
        self.assertIn('href="mailto:info@example.com"', html)
        self.assertIn('href="#packages"', html)

    def test_tel_href_parsing(self):
        self.assertEqual(tel_href('+966 56 633 1262'), 'tel:+966566331262')
        self.assertEqual(tel_href('056 633 1262'), 'tel:+966566331262')
        self.assertEqual(tel_href('00966566331262'), 'tel:+966566331262')
        self.assertEqual(tel_href('966566331262'), 'tel:+966566331262')
        self.assertIsNone(tel_href('call us'))
        self.assertIsNone(tel_href('12'))

    def test_two_numbers_make_two_links(self):
        InfoSlot.objects.filter(key='phone').update(value='056 633 1262 · 011 404 0188')
        cache.clear()
        html = self.client.get('/').content.decode()
        self.assertIn('href="tel:+966566331262"', html)
        self.assertIn('href="tel:+966114040188"', html)

    def test_unparseable_number_is_plain_text(self):
        InfoSlot.objects.filter(key='phone').update(value='ask at reception')
        cache.clear()
        html = self.client.get('/').content.decode()
        strip = html[html.index('class="info-strip"'):html.index('</section>', html.index('class="info-strip"'))]
        self.assertIn('ask at reception', strip)
        self.assertNotIn('href="tel:', strip)

    def test_arabic_digits_in_text_not_in_href_or_email(self):
        html = self.client.get('/ar/').content.decode()
        self.assertIn('+٩٦٦ ٥٦ ٦٣٣ ١٢٦٢', html)
        self.assertIn('href="tel:+966566331262"', html)
        self.assertIn('من ٦ صباحًا إلى ١١ مساءً', html)
        self.assertIn('>info@example.com<', html)
        self.assertIn('<bdi dir="ltr">', html)
        self.assertEqual(arabic_digits('0123456789'), '٠١٢٣٤٥٦٧٨٩')

    def test_english_page_keeps_western_digits(self):
        html = self.client.get('/').content.decode()
        self.assertIn('+966 56 633 1262', html)
        self.assertNotIn('٩٦٦', html)

    def test_query_count_cold_and_warm(self):
        cache.clear()
        with self.assertNumQueries(1):
            get_info_slots('en', UI['en'])
        with self.assertNumQueries(0):
            get_info_slots('en', UI['en'])

    def test_saving_a_slot_clears_the_cache(self):
        get_info_slots('en', UI['en'])
        slot = InfoSlot.objects.get(key='hours')
        slot.value = '7 AM - 10 PM'
        slot.save()
        texts = [p['text'] for s in get_info_slots('en', UI['en']) for p in s['parts']]
        self.assertIn('7 AM - 10 PM', texts)

    def test_database_error_does_not_break_the_page(self):
        cache.clear()
        with mock.patch('landingpage.infostrip.InfoSlot.objects') as objects, \
                self.assertLogs('landingpage.infostrip', level='ERROR'):
            objects.filter.side_effect = DatabaseError('boom')
            response = self.client.get('/')
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'info-swiper')

    def test_validation(self):
        bad_link = InfoSlot(key='phone', value='056 633 1262', link_href='https://example.com')
        with self.assertRaises(ValidationError):
            bad_link.clean()
        http_link = InfoSlot(key='location', value='Riyadh', link_href='http://maps.example.com')
        with self.assertRaises(ValidationError):
            http_link.clean()
        InfoSlot(key='location', value='Riyadh', link_href='https://maps.example.com').clean()
        with self.assertRaises(ValidationError):
            InfoSlot(key='email', value='not-an-email').clean()
        with self.assertRaises(ValidationError):
            InfoSlot(key='hours', value='').clean()
        InfoSlot(key='packages').clean()


from urllib.parse import parse_qs, urlsplit  # noqa: E402

from .models import ServiceEnquiryItem  # noqa: E402
from .serviceenquiry import get_service_section  # noqa: E402
from .whatsapp import normalize_whatsapp  # noqa: E402

DEFAULT_NUMBER = '966566331262'


def set_default(number=DEFAULT_NUMBER):
    """The default WhatsApp number is the Info strip phone slot; '' removes it."""
    if number:
        InfoSlot.objects.update_or_create(key='phone', defaults={'value': number})
    else:
        InfoSlot.objects.filter(key='phone').delete()


class ServiceEnquiryTests(TestCase):
    def setUp(self):
        cache.clear()
        set_default()

    def hrefs(self, url='/'):
        html = self.client.get(url).content.decode()
        if 'id="service-enquiry"' not in html:
            return []
        html = html.split('id="service-enquiry"', 1)[1].split('</section>', 1)[0]
        return re.findall(r'href="(https://wa\.me/[^"]+)"', html)

    def test_seed_items_render_with_default_number(self):
        hrefs = self.hrefs()
        self.assertEqual(len(hrefs), 9)
        self.assertTrue(all(h.startswith(f'https://wa.me/{DEFAULT_NUMBER}?text=') for h in hrefs))
        self.assertEqual(hrefs[0], f'https://wa.me/{DEFAULT_NUMBER}?text='
                                   'Hello%2C%20I%20would%20like%20to%20enquire%20about%20Doctor%20Consultation.')

    def test_item_with_own_number(self):
        ServiceEnquiryItem.objects.filter(name_en='Family & children').update(whatsapp_number='966501234567')
        cache.clear()
        url = [h for h in self.hrefs() if '501234567' in h][0]
        self.assertTrue(url.startswith('https://wa.me/966501234567?text='))
        self.assertIn('%26', url)
        self.assertNotIn('&', url.split('?text=')[1])
        text = parse_qs(urlsplit(url).query)['text'][0]
        self.assertEqual(text, 'Hello, I would like to enquire about Family & children.')

    def test_arabic_page_uses_arabic_name_and_message(self):
        url = self.hrefs('/ar/')[0]
        self.assertEqual(
            url,
            'https://wa.me/966566331262?text=%D9%85%D8%B1%D8%AD%D8%A8%D8%A7%D9%8B%D8%8C%20%D8%A3%D9%88%D8%AF%20'
            '%D8%A7%D9%84%D8%A7%D8%B3%D8%AA%D9%81%D8%B3%D8%A7%D8%B1%20%D8%B9%D9%86%20%D8%A7%D8%B3%D8%AA%D8%B4'
            '%D8%A7%D8%B1%D8%A9%20%D8%B7%D8%A8%D9%8A%D8%A8.')
        self.assertContains(self.client.get('/ar/'), 'اختر خدمتك')

    def test_custom_message_is_used(self):
        ServiceEnquiryItem.objects.filter(name_en='Baladiya').update(message_en='Hi, {service} please')
        cache.clear()
        texts = [parse_qs(urlsplit(h).query)['text'][0] for h in self.hrefs()]
        self.assertIn('Hi, Baladiya please', texts)

    def test_no_default_and_no_own_number_omits_item(self):
        set_default('')
        ServiceEnquiryItem.objects.filter(name_en='New Iqama').update(whatsapp_number='966501234567')
        cache.clear()
        self.assertEqual(len(self.hrefs()), 1)

    def test_no_usable_items_omits_section(self):
        set_default('')
        response = self.client.get('/')
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'id="service-enquiry"')
        self.assertNotContains(response, 'service-enquiry.css')

    def test_changing_default_number_updates_links(self):
        self.hrefs()
        set_default('+966 51 111 1111')
        self.assertTrue(all('wa.me/966511111111' in h for h in self.hrefs()))

    def test_deactivated_item_disappears_and_order_follows_sort_order(self):
        ServiceEnquiryItem.objects.filter(name_en='Baladiya').update(is_active=False)
        ServiceEnquiryItem.objects.filter(name_en='Malaysian visa').update(sort_order=1)
        cache.clear()
        html = self.client.get('/').content.decode()
        self.assertNotIn('>Baladiya<', html)
        self.assertLess(html.index('Malaysian visa'), html.index('Doctor Consultation'))

    def test_markup(self):
        InfoSlot.objects.all().delete()
        make_slots()
        cache.clear()
        html = self.client.get('/').content.decode()
        self.assertIn('aria-labelledby="service-enquiry-title"', html)
        self.assertEqual(html.count('class="se-item"'), 9)
        self.assertIn('target="_blank" rel="noopener noreferrer"', html)
        self.assertIn('<h2 id="service-enquiry-title"', html)
        self.assertLess(html.index('class="info-strip"'), html.index('id="service-enquiry"'))

    def test_query_count_cold_and_warm(self):
        cache.clear()
        with self.assertNumQueries(2):
            get_service_section('en', UI['en'])
        with self.assertNumQueries(0):
            get_service_section('en', UI['en'])

    def test_database_error_does_not_break_the_page(self):
        cache.clear()
        with mock.patch('landingpage.serviceenquiry.default_whatsapp', side_effect=DatabaseError('boom')), \
                self.assertLogs('landingpage.serviceenquiry', level='ERROR'):
            response = self.client.get('/')
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'id="service-enquiry"')

    def test_normalize_whatsapp(self):
        for raw in ('+966 56 633 1262', '00966566331262', '(966) 56-633-1262', '056 633 1262', '966566331262'):
            self.assertEqual(normalize_whatsapp(raw), '966566331262', raw)
        self.assertEqual(normalize_whatsapp(''), '')
        for bad in ('call me', '1234567', '1' * 16, '0123456789012', '+966-AB-123'):
            with self.assertRaises(ValidationError, msg=bad):
                normalize_whatsapp(bad)

    def test_item_validation(self):
        with self.assertRaises(ValidationError):
            ServiceEnquiryItem(name_en='X', name_ar='', is_active=True).clean()
        ServiceEnquiryItem(name_en='X', name_ar='', is_active=False).clean()
        item = ServiceEnquiryItem(name_en='X', name_ar='س', whatsapp_number='+966 50 123 4567')
        item.clean()
        self.assertEqual(item.whatsapp_number, '966501234567')
        for bad in ('Hello {name}', 'see https://x.com', 'two\nlines', 'oops {service'):
            with self.assertRaises(ValidationError, msg=bad):
                ServiceEnquiryItem(name_en='X', name_ar='س', message_en=bad).full_clean()
        ServiceEnquiryItem(name_en='X', name_ar='س', message_en='About {service}').full_clean()
        with self.assertRaises(ValidationError):
            ServiceEnquiryItem(name_en='X', name_ar='س', message_en='a' * 301).full_clean()

    def test_whatsapp_slot_is_the_default_and_beats_phone(self):
        InfoSlot.objects.create(key='whatsapp', value='+966 50 123 4567', order=9)
        cache.clear()
        self.assertTrue(all('wa.me/966501234567' in h for h in self.hrefs()))
        InfoSlot.objects.filter(key='whatsapp').update(is_enabled=False)  # hidden in the strip, still the default
        cache.clear()
        self.assertTrue(all('wa.me/966501234567' in h for h in self.hrefs()))

    def test_whatsapp_slot_in_strip_links_to_wa_me_and_validates(self):
        InfoSlot.objects.create(key='whatsapp', value='056 633 1262', order=9)
        cache.clear()
        html = self.client.get('/').content.decode()
        self.assertIn('href="https://wa.me/966566331262"', html)
        self.assertIn('WhatsApp us', html)
        with self.assertRaises(ValidationError):
            InfoSlot(key='whatsapp', value='call me').clean()
        with self.assertRaises(ValidationError):
            InfoSlot(key='whatsapp', value='').clean()

    def test_default_is_first_number_of_phone_slot(self):
        set_default('056 633 1262 · 011 404 0188')
        self.assertTrue(all('wa.me/966566331262' in h for h in self.hrefs()))
        set_default('ask at reception')
        self.assertEqual(self.hrefs(), [])

    def test_effective_number(self):
        item = ServiceEnquiryItem(name_en='X')
        self.assertEqual(item.effective_whatsapp_number('966500000000'), '966500000000')
        self.assertIsNone(item.effective_whatsapp_number(''))
        item.whatsapp_number = '966511111111'
        self.assertEqual(item.effective_whatsapp_number('966500000000'), '966511111111')


SAT_NOON = datetime(2026, 12, 5, 9, 0, tzinfo=timezone.utc)  # Saturday 12:00 in Riyadh
EN_URL = ('https://wa.me/966566331262?text=Hello%2C%20I%20would%20like%20to%20enquire%20about%20an%20appointment%20'
          'with%20Dr.%20Mohammed%20Kamal%20%28General%20Medicine%29.')
AR_URL = ('https://wa.me/966566331262?text=%D9%85%D8%B1%D8%AD%D8%A8%D8%A7%D9%8B%D8%8C%20%D8%A3%D9%88%D8%AF%20'
          '%D8%A7%D9%84%D8%A7%D8%B3%D8%AA%D9%81%D8%B3%D8%A7%D8%B1%20%D8%B9%D9%86%20%D9%85%D9%88%D8%B9%D8%AF%20'
          '%D9%85%D8%B9%20%D8%AF.%20%D9%85%D8%AD%D9%85%D8%AF%20%D9%83%D9%85%D8%A7%D9%84%20%28'
          '%D8%A7%D9%84%D8%B7%D8%A8%20%D8%A7%D9%84%D8%B9%D8%A7%D9%85%29.')


class DoctorsSectionTests(TestCase):
    """The seed migration provides 4 doctors, 7 departments, sample schedules and one override."""

    def setUp(self):
        cache.clear()
        set_default()
        # migration 0009 adds more doctors; these tests use the original four
        Doctor.objects.filter(slug__in=('sayed-nadeem', 'fathima-buhari', 'emtithal', 'kamran-siddiqui')).delete()
        Department.objects.filter(doctors__isnull=True, name_en__in=('Senior Medicine Specialist', 'General Physician', 'Pathologist')).delete()

    def cards(self, now=SAT_NOON, lang='en'):
        section = get_doctors_section(lang, UI[lang], now=now)
        return {c['slug']: c for c in section['cards']}

    def test_both_pages_render_four_cards(self):
        for url in ('/', '/ar/'):
            html = self.client.get(url).content.decode()
            self.assertEqual(html.count('class="dr-card"'), 4)
            self.assertIn('aria-labelledby="doctors-title"', html)
            self.assertEqual(html.count('class="dr-name"'), 4)
        self.assertIn('د. محمد كمال', self.client.get('/ar/').content.decode())

    def test_chips_only_for_departments_with_doctors(self):
        section = get_doctors_section('en', UI['en'], now=SAT_NOON)
        self.assertEqual([c['label'] for c in section['chips']], ['General Medicine', 'Dental Health', 'General Surgery'])

    def test_todays_schedule_states(self):
        cards = self.cards()
        self.assertEqual([t['text'] for t in cards['mohammed-kamal']['times']], ['9 AM – 1 PM', '5 PM – 9 PM'])
        self.assertEqual([t['text'] for t in cards['mohammed-salim-khan']['times']], ['4 PM – 9 PM'])
        self.assertEqual(cards['sajith-mohanan']['status'], 'Please confirm with clinic')
        self.assertEqual([c['on_duty'] for c in cards.values()], [True, True, False, False])

    def test_override_and_period(self):
        leave = self.cards(now=datetime(2026, 12, 12, 9, 0, tzinfo=timezone.utc))['regi-kurian']
        self.assertEqual((leave['status'], leave['result_note']), ('Off today', 'On leave until 20 Dec'))
        ramadan = self.cards(now=datetime(2027, 2, 13, 18, 0, tzinfo=timezone.utc))['mohammed-salim-khan']  # Saturday
        self.assertEqual(ramadan['times'], [{'text': '10 PM – 2 AM', 'overnight': True}])
        friday = self.cards(now=datetime(2027, 2, 12, 9, 0, tzinfo=timezone.utc))['mohammed-salim-khan']
        self.assertEqual(friday['status'], 'Off today')

    def test_rollover_changes_the_day(self):
        now = datetime(2027, 2, 12, 21, 30, tzinfo=timezone.utc)  # Saturday 00:30 in Riyadh, Ramadan
        self.assertEqual(self.cards(now=now)['mohammed-salim-khan']['times'][0]['text'], '10 PM – 2 AM')
        self.assertEqual(self.cards(now=now)['mohammed-salim-khan']['on_duty'], True)
        DoctorsSettings.objects.update(schedule_rollover=time(4, 0))
        cache.clear()
        card = self.cards(now=now)['mohammed-salim-khan']  # still Friday: off
        self.assertEqual((card['status'], card['on_duty']), ('Off today', False))

    def test_arabic_digits_and_text(self):
        cards = self.cards(lang='ar')
        self.assertEqual(cards['mohammed-kamal']['times'][0]['text'], '٩ ص – ١ م')
        self.assertEqual(cards['sajith-mohanan']['status'], 'يرجى التأكد من العيادة')

    def test_on_duty_attribute_in_html(self):
        html = self.client.get('/').content.decode()
        self.assertEqual(html.count('data-on-duty-today="true"') + html.count('data-on-duty-today="false"'), 4)

    def test_whatsapp_links_match_spec(self):
        self.assertEqual(self.cards()['mohammed-kamal']['enquire_href'], EN_URL)
        self.assertEqual(self.cards(lang='ar')['mohammed-kamal']['enquire_href'], AR_URL)

    def test_number_resolution(self):
        Doctor.objects.filter(slug='mohammed-kamal').update(whatsapp_number='966501234567')
        cache.clear()
        self.assertTrue(self.cards()['mohammed-kamal']['enquire_href'].startswith('https://wa.me/966501234567?text='))
        set_default('')
        cache.clear()
        cards = self.cards()
        self.assertIsNone(cards['sajith-mohanan']['enquire_href'])
        self.assertIsNone(cards['sajith-mohanan']['details_href'])
        self.assertTrue(cards['mohammed-kamal']['enquire_href'])

    def test_more_details_follows_the_flag(self):
        card = self.cards()['mohammed-kamal']
        self.assertEqual((card['details_href'], card['details_external']), (card['enquire_href'], True))
        with mock.patch('landingpage.doctors.DETAIL_PAGES_ENABLED', True):
            card = self.cards()['mohammed-kamal']
            ar_href = self.cards(lang='ar')['mohammed-kamal']['details_href']
        self.assertEqual((card['details_href'], card['details_external']), ('/doctors/mohammed-kamal/', False))
        self.assertEqual(ar_href, '/ar/doctors/mohammed-kamal/')

    def test_unpublished_doctor_is_absent(self):
        Doctor.objects.filter(slug='regi-kurian').update(is_published=False)
        cache.clear()
        html = self.client.get('/').content.decode()
        self.assertNotIn('Regi Kurian', html)
        self.assertEqual(html.count('class="dr-card"'), 3)

    def test_no_doctors_omits_section(self):
        Doctor.objects.all().delete()
        cache.clear()
        response = self.client.get('/')
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'id="doctors"')
        self.assertNotContains(response, 'doctors.css')

    def test_cache_cleared_by_each_model(self):
        self.client.get('/')
        dept = Department.objects.get(slug='general-medicine')
        dept.name_en = 'GP Care'
        dept.save()
        self.assertIn('GP Care', self.client.get('/').content.decode())
        today = schedule_date(datetime.now(timezone.utc), time(0)).weekday()
        DoctorScheduleSlot.objects.filter(doctor__slug='mohammed-kamal', weekday=today).delete()
        slot = DoctorScheduleSlot(doctor=Doctor.objects.get(slug='mohammed-kamal'), weekday=today, sort_order=1,
                                  slot_type='working', start_time=time(9), end_time=time(12))
        slot.save()
        self.assertIn('9 AM – 12 PM', self.client.get('/').content.decode().replace('\xa0', ' '))
        DoctorsSettings.objects.update_or_create(pk=1, defaults={'enquiry_whatsapp': '966544444444'})
        self.assertIn('wa.me/966544444444', self.client.get('/').content.decode().split('id="doctors"')[1])
        DoctorsSettings.objects.update(enquiry_whatsapp=None)
        set_default('966599999999')
        self.assertIn('wa.me/966599999999', self.client.get('/').content.decode().split('id="doctors"')[1])

    def test_override_changes_clear_cache(self):
        o = ScheduleOverride.objects.create(date_from=date(2026, 12, 5), date_to=date(2026, 12, 5),
                                            applies_to_all_doctors=True, note_en='National holiday')
        html = get_doctors_section('en', UI['en'], now=SAT_NOON)
        self.assertEqual({c['result_note'] for c in html['cards']}, {'National holiday'})
        o.doctors.add(Doctor.objects.first())  # m2m change also clears the cache
        ScheduleOverrideSlot.objects.create(override=o, start_time=time(8), end_time=time(9))

    def test_query_budget(self):
        cache.clear()
        with self.assertNumQueries(7):  # 5 section queries + settings + default number
            get_doctors_section('en', UI['en'], now=SAT_NOON)
        with self.assertNumQueries(0):
            get_doctors_section('en', UI['en'], now=SAT_NOON)

    def test_database_error_omits_section(self):
        with mock.patch('landingpage.doctors._load_raw', side_effect=DatabaseError('boom')):
            response = self.client.get('/')
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'id="doctors"')

    def test_jsonld_lists_published_doctors(self):
        html = self.client.get('/').content.decode()
        self.assertEqual(html.count('"@type": "Physician"'), 4)
        self.assertIn('"name": "Dr. Mohammed Kamal"', html)
        self.assertNotIn('Dr. TODO Name', html)

    def test_markup_and_assets(self):
        html = self.client.get('/').content.decode()
        self.assertIn('doctors.css', html)
        self.assertIn('doctors.js', html)
        self.assertEqual(html.count('rel="noopener noreferrer"') >= 8, True)
        self.assertIn('<bdi dir="ltr">', html)  # times, whichever weekday it is today
        self.assertNotIn('prefers-reduced-motion', open('landingpage/static/css/doctors.css', encoding='utf-8').read().replace(
            'ignores the OS reduced-motion', ''))


class DoctorsModelTests(TestCase):
    def test_periods_cannot_overlap(self):
        SchedulePeriod.objects.create(name_en='A', date_from=date(2030, 1, 1), date_to=date(2030, 1, 31))
        with self.assertRaises(ValidationError):
            SchedulePeriod(name_en='B', date_from=date(2030, 1, 20), date_to=date(2030, 2, 5)).full_clean()
        SchedulePeriod(name_en='B', date_from=date(2030, 2, 1), date_to=date(2030, 2, 5)).full_clean()
        SchedulePeriod(name_en='C', date_from=date(2030, 1, 20), date_to=date(2030, 2, 5), is_active=False).full_clean()

    def test_slot_validation(self):
        doctor = Doctor.objects.get(slug='mohammed-kamal')
        with self.assertRaises(ValidationError):
            DoctorScheduleSlot(doctor=doctor, weekday=0, slot_type='working', start_time=time(9), end_time=time(9)).full_clean()
        with self.assertRaises(ValidationError):
            DoctorScheduleSlot(doctor=doctor, weekday=0, slot_type='working').full_clean()
        DoctorScheduleSlot(doctor=doctor, weekday=0, slot_type='off').full_clean()

    def test_published_doctor_needs_arabic_name(self):
        dept = Department.objects.first()
        with self.assertRaises(ValidationError):
            Doctor(name_en='A B', slug='a-b', department=dept, is_published=True).full_clean()

    def test_settings_rollover_limit_and_singleton(self):
        with self.assertRaises(ValidationError):
            DoctorsSettings(schedule_rollover=time(7, 0)).full_clean()
        DoctorsSettings(pk=5).save()
        self.assertEqual(DoctorsSettings.objects.count(), 1)

    def test_override_needs_dates_in_order(self):
        with self.assertRaises(ValidationError):
            ScheduleOverride(date_from=date(2026, 1, 5), date_to=date(2026, 1, 1)).full_clean()


class DoctorsAdminTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client.force_login(get_user_model().objects.create_superuser('admin', 'a@example.com', 'x'))

    def test_pages_load(self):
        doctor = Doctor.objects.get(slug='mohammed-kamal')
        for name, args in (('landingpage_doctor_changelist', ()), ('landingpage_doctor_change', (doctor.pk,)),
                           ('landingpage_scheduleoverride_changelist', ()), ('landingpage_scheduleoverride_add', ()),
                           ('landingpage_department_changelist', ()), ('landingpage_doctorssettings_changelist', ()),
                           ('landingpage_scheduleperiod_changelist', ())):
            self.assertEqual(self.client.get(reverse(f'admin:{name}', args=args)).status_code, 200, name)

    def test_override_filter_defaults_to_upcoming(self):
        ScheduleOverride.objects.create(date_from=date(2020, 1, 1), date_to=date(2020, 1, 2), applies_to_all_doctors=True, note_en='Old')
        url = reverse('admin:landingpage_scheduleoverride_changelist')
        self.assertNotContains(self.client.get(url), 'Old</a>')
        self.assertContains(self.client.get(url + '?when=expired'), 'Old')

    def test_copy_day_action(self):
        doctor = Doctor.objects.get(slug='mohammed-kamal')
        url = reverse('admin:landingpage_doctor_changelist')
        data = {'action': 'copy_day_to_days', '_selected_action': [doctor.pk]}
        self.assertContains(self.client.post(url, data), 'to these days')
        data.update(apply='1', source_day='1', target_days=['2', '3'])
        self.client.post(url, data)
        tue = list(doctor.slots.filter(period=None, weekday=1).values_list('start_time', 'end_time'))
        wed = list(doctor.slots.filter(period=None, weekday=2).values_list('start_time', 'end_time'))
        self.assertEqual(tue, wed)

    def test_copy_regular_to_period_action(self):
        doctor = Doctor.objects.get(slug='mohammed-kamal')
        period = SchedulePeriod.objects.create(name_en='Summer', date_from=date(2030, 6, 1), date_to=date(2030, 8, 31))
        self.client.post(reverse('admin:landingpage_doctor_changelist'),
                         {'action': 'copy_regular_to_period', '_selected_action': [doctor.pk], 'apply': '1', 'period': period.pk})
        self.assertEqual(doctor.slots.filter(period=period).count(), doctor.slots.filter(period=None).count())


# ---- Insurance section -------------------------------------------------------------------------------------------
import io  # noqa: E402
import os  # noqa: E402
import shutil  # noqa: E402
import tempfile  # noqa: E402
from pathlib import Path  # noqa: E402

from django.core.files.uploadedfile import SimpleUploadedFile  # noqa: E402
from django.test import override_settings  # noqa: E402
from PIL import Image  # noqa: E402

from .insurance import get_insurance_section  # noqa: E402
from .models import InsuranceProvider, InsuranceSettings, validate_insurance_logo  # noqa: E402

INS_MEDIA = Path(tempfile.mkdtemp(prefix='ins-media-'))


def png_bytes(size=(240, 240)):
    buf = io.BytesIO()
    Image.new('RGBA', size, (10, 120, 140, 255)).save(buf, 'PNG')
    return buf.getvalue()


def make_providers(n, logo=False, start=0):
    out = []
    for i in range(start, start + n):
        p = InsuranceProvider(name_en=f'Insurer {i}', name_ar=f'شركة {i}', sort_order=i)
        if logo:
            p.logo.save(f'l{i}.png', SimpleUploadedFile(f'l{i}.png', png_bytes()), save=False)
        p.save()
        out.append(p)
    return out


@override_settings(MEDIA_ROOT=INS_MEDIA)
class InsuranceSectionTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(INS_MEDIA, ignore_errors=True)

    def setUp(self):
        cache.clear()
        set_default()
        InsuranceProvider.objects.all().delete()

    def html(self, url='/'):
        page = self.client.get(url).content.decode()
        return page.split('id="insurance"')[1].split('</section>')[0] if 'id="insurance"' in page else ''

    def test_no_providers_renders_text_and_buttons_without_strip(self):
        html = self.html()
        self.assertIn('ins-card--solo', html)
        self.assertNotIn('ins-strip', html)
        self.assertIn('Planning to use your insurance?', html)
        self.assertIn('wa.me/', html)

    def test_few_providers_are_static_without_duplicates(self):
        make_providers(4)
        html = self.html()
        self.assertIn('data-animate="0"', html)
        self.assertNotIn('ins-dup', html)
        self.assertEqual(html.count('class="ins-tile"'), 4)

    def test_many_providers_animate_with_hidden_duplicates(self):
        make_providers(6)
        html = self.html()
        self.assertIn('data-animate="1"', html)
        dups = re.findall(r'<li class="ins-tile ins-dup"[^>]*>', html)
        self.assertGreaterEqual(len(dups), 6)
        self.assertTrue(all('aria-hidden="true"' in d and 'inert' in d for d in dups))
        self.assertEqual(html.count('class="ins-tile"'), 6)

    def test_duration_scales_with_count(self):
        make_providers(6)
        a = get_insurance_section('en', UI['en'])['duration']
        make_providers(6, start=6)
        cache.clear()
        b = get_insurance_section('en', UI['en'])['duration']
        self.assertEqual(b, round(2 * a, 1))

    def test_inactive_hidden_and_arabic_names_alt(self):
        make_providers(5, logo=True)
        InsuranceProvider.objects.filter(name_en='Insurer 0').update(is_active=False)
        cache.clear()
        html = self.html('/ar/')
        self.assertNotIn('شركة 0', html)
        self.assertIn('شركة 1', html)
        self.assertIn('شعار تأمين شركة 1', html)
        self.assertIn('استفسر عبر واتساب', html)

    def test_logo_variants_created_and_removed(self):
        (p,) = make_providers(1, logo=True)
        webp = INS_MEDIA / 'insurance' / p.logo_urls()['webp'].rsplit('/', 1)[1]
        self.assertTrue(webp.exists())
        with Image.open(webp) as im:
            self.assertEqual(im.size, (300, 150))
        p.delete()
        self.assertFalse(webp.exists())

    def test_numbers_override_and_fallback(self):
        make_providers(1)
        html = self.html()
        self.assertIn('wa.me/' + re.sub(r'\D', '', DEFAULT_NUMBER), html)  # Info strip default
        InsuranceSettings.objects.update_or_create(pk=1, defaults={'whatsapp': '966511111111', 'phone': '+966522222222'})
        html = self.html()
        self.assertIn('wa.me/966511111111', html)
        self.assertIn('tel:+966522222222', html)
        self.assertIn('Hello%2C%20I%20would%20like%20to%20check', html)
        self.assertIn('%D9%85%D8%B1%D8%AD%D8%A8%D8%A7', self.html('/ar/'))  # Arabic message

    def test_no_numbers_anywhere_hides_buttons(self):
        set_default('')
        InsuranceSettings.objects.update_or_create(pk=1, defaults={'whatsapp': None, 'phone': None})
        html = self.html()
        self.assertNotIn('ins-actions', html)
        self.assertIn('Planning to use your insurance?', html)

    def test_cache_cleared_by_each_change(self):
        (p,) = make_providers(1)
        self.assertIn('Insurer 0', self.html())
        p.name_en = 'Renamed'
        p.save()
        self.assertIn('Renamed', self.html())
        InsuranceSettings.objects.update_or_create(pk=1, defaults={'whatsapp': '966533333333'})
        self.assertIn('wa.me/966533333333', self.html())
        set_default('+966 50 999 9999')
        self.assertIn('tel:+966509999999', self.html().replace('966522222222', ''))

    def test_warm_cache_uses_no_queries(self):
        make_providers(3)
        get_insurance_section('en', UI['en'])
        with self.assertNumQueries(0):
            get_insurance_section('en', UI['en'])

    def test_database_error_omits_section(self):
        with mock.patch('landingpage.insurance._build', side_effect=DatabaseError('boom')):
            response = self.client.get('/')
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('id="insurance"', response.content.decode())


@override_settings(MEDIA_ROOT=INS_MEDIA)
class InsuranceModelTests(TestCase):
    def upload(self, data, name='x.png'):
        return SimpleUploadedFile(name, data)

    def test_logo_validation(self):
        validate_insurance_logo(self.upload(png_bytes()))
        with self.assertRaises(ValidationError):
            validate_insurance_logo(self.upload(b'<svg xmlns="http://www.w3.org/2000/svg"/>', 'x.svg'))
        with self.assertRaises(ValidationError):
            validate_insurance_logo(self.upload(png_bytes((60, 60))))
        big = io.BytesIO()
        Image.frombytes('RGB', (400, 400), os.urandom(400 * 400 * 3)).save(big, 'PNG')
        with self.assertRaises(ValidationError):
            validate_insurance_logo(self.upload(big.getvalue()))

    def test_arabic_name_required_when_active(self):
        with self.assertRaises(ValidationError):
            InsuranceProvider(name_en='X', is_active=True).full_clean(exclude=['logo'])
        InsuranceProvider(name_en='X', is_active=False).full_clean(exclude=['logo'])

    def test_settings_numbers_validated_and_normalised(self):
        s = InsuranceSettings(whatsapp='056 633 1262', phone='')
        s.full_clean()
        self.assertEqual((s.whatsapp, s.phone), ('966566331262', None))
        with self.assertRaises(ValidationError):
            InsuranceSettings(whatsapp='abc').full_clean()
        with self.assertRaises(ValidationError):
            InsuranceSettings(phone='12').full_clean()


class InsuranceAdminTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client.force_login(get_user_model().objects.create_superuser('admin', 'a@example.com', 'x'))

    def test_pages_load_and_settings_single(self):
        for name in ('landingpage_insuranceprovider_changelist', 'landingpage_insuranceprovider_add',
                     'landingpage_insurancesettings_changelist'):
            self.assertEqual(self.client.get(reverse(f'admin:{name}')).status_code, 200, name)
        self.assertEqual(self.client.get(reverse('admin:landingpage_insurancesettings_add')).status_code, 403)

    def test_warning_above_24_active(self):
        InsuranceProvider.objects.all().delete()  # drop the providers seeded by migration 0028
        for i in range(25):
            InsuranceProvider.objects.create(name_en=f'P{i}', name_ar=f'ش{i}')
        response = self.client.get(reverse('admin:landingpage_insuranceprovider_changelist'))
        self.assertContains(response, '25 insurance providers are active')


# ---- Health Checkup Packages ----
from datetime import timedelta  # noqa: E402
from decimal import Decimal  # noqa: E402

from .models import HealthPackage, PackageTest  # noqa: E402
from . import packages as packages_module  # noqa: E402
from .packages import get_packages_section, resolve_price  # noqa: E402

PK_MEDIA = Path(tempfile.mkdtemp(prefix='pk-media-'))
TODAY = date(2027, 3, 10)
D = Decimal


class ResolvePriceTests(TestCase):
    def r(self, actual, offer, start=None, end=None):
        return resolve_price(actual, offer, start, end, TODAY)

    def test_valid_offer(self):
        p = self.r(D(1250), D(900))
        self.assertEqual((p.state, p.actual, p.offer, p.pct), ('offer', D(1250), D(900), 28))

    def test_actual_only(self):
        self.assertEqual(self.r(D(1250), None).state, 'actual')

    def test_neither(self):
        self.assertEqual(self.r(None, None).state, 'none')

    def test_offer_only_is_none(self):
        self.assertEqual(self.r(None, D(900)).state, 'none')

    def test_expired_offer(self):
        self.assertEqual(self.r(D(1250), D(900), end=TODAY - timedelta(days=1)).state, 'actual')

    def test_offer_not_started(self):
        self.assertEqual(self.r(D(1250), D(900), start=TODAY + timedelta(days=1)).state, 'actual')

    def test_offer_not_below_actual(self):
        self.assertEqual(self.r(D(900), D(900)).state, 'actual')
        self.assertEqual(self.r(D(900), D(1000)).state, 'actual')

    def test_last_day_still_valid(self):
        self.assertEqual(self.r(D(1250), D(900), end=TODAY).state, 'offer')

    def test_no_dates_always_valid(self):
        self.assertEqual(self.r(D(1250), D(900)).state, 'offer')

    def test_percentage_rounds_down(self):
        self.assertEqual(self.r(D(1250), D(900)).pct, 28)  # 28.0 exactly
        self.assertEqual(self.r(D(300), D(250)).pct, 16)   # 16.66...


def make_package(title='Gold', ar='ذهب', tests=('CBC', 'ALT'), **fields):
    p = HealthPackage.objects.create(title_en=title, title_ar=ar, subtitle_en='Sub', subtitle_ar='وصف', **fields)
    for i, name in enumerate(tests):
        PackageTest.objects.create(package=p, name_en=name, sort_order=i)
    return p


@override_settings(MEDIA_ROOT=PK_MEDIA)
class PackagesSectionTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(PK_MEDIA, ignore_errors=True)

    def setUp(self):
        cache.clear()
        set_default()
        HealthPackage.objects.all().delete()

    def section(self, lang='en', today=TODAY):
        return get_packages_section(lang, UI[lang], today=today)

    def html(self, url='/'):
        page = self.client.get(url).content.decode()
        return page.split('id="packages"')[1].split('</section>')[0] if 'id="packages"' in page else ''

    def test_no_active_packages_omits_section(self):
        make_package(is_active=False)
        self.assertIsNone(self.section())
        self.assertEqual(self.html(), '')
        self.assertEqual(self.client.get('/').status_code, 200)

    def test_card_content_and_order(self):
        make_package('B', 'ب', sort_order=2)
        make_package('A', 'أ', sort_order=1, actual_price=D('1250'), offer_price=D(900))
        s = self.section()
        self.assertEqual([c['title'] for c in s['cards']], ['A', 'B'])
        self.assertEqual([c['num'] for c in s['cards']], ['01', '02'])
        self.assertEqual(s['cards'][0]['price']['state'], 'offer')
        self.assertEqual(s['cards'][1]['price']['state'], 'none')

    def test_arabic_digits_and_names(self):
        make_package('A', 'باقة', actual_price=D('1250'), offer_price=D(900))
        c = self.section('ar')['cards'][0]
        self.assertEqual(c['title'], 'باقة')
        self.assertEqual(c['num'], '٠١')
        self.assertIn('٩٠٠', str(c['price']['offer']))
        self.assertIn('ر.س', str(c['price']['offer']))
        self.assertIn('١٬٢٥٠', str(c['price']['actual']))

    def test_english_money_format(self):
        make_package(actual_price=D('1250.50'))
        self.assertIn('SAR <bdi dir="ltr">1,250.50</bdi>', str(self.section()['cards'][0]['price']['actual']))

    def test_savings_and_end_date(self):
        make_package(actual_price=D(1250), offer_price=D(900), offer_valid_until=date(2027, 3, 12))
        price = self.section()['cards'][0]['price']
        self.assertEqual(price['save'], 'Save 28%')
        self.assertEqual(price['ends'], 'Offer ends 12 Mar 2027')
        self.assertEqual(self.section('ar')['cards'][0]['price']['ends'], 'ينتهي العرض ١٢ مارس ٢٠٢٧')

    def test_expired_offer_reverts_even_with_warm_cache(self):
        make_package(actual_price=D(1250), offer_price=D(900), offer_valid_until=TODAY)
        self.assertEqual(self.section(today=TODAY)['cards'][0]['price']['state'], 'offer')
        self.assertEqual(self.section(today=TODAY + timedelta(days=1))['cards'][0]['price']['state'], 'actual')

    def test_all_tests_shown_and_long_lists_scroll(self):
        make_package(tests=[f'T{i}' for i in range(8)])
        c = self.section()['cards'][0]
        self.assertEqual(len(c['tests']), 8)
        self.assertTrue(c['scrolls'])
        make_package('Short', 'قصير', tests=['A', 'B'])
        self.assertFalse(self.section()['cards'][1]['scrolls'])

    def test_arabic_test_name_falls_back_to_english(self):
        p = make_package(tests=())
        PackageTest.objects.create(package=p, name_en='CBC')
        PackageTest.objects.create(package=p, name_en='Liver', name_ar='الكبد', sort_order=1)
        self.assertEqual(self.section('ar')['cards'][0]['tests'], ['CBC', 'الكبد'])

    def test_whatsapp_links_en_and_ar(self):
        make_package('Platinum checkup', 'البلاتينية', actual_price=D(1250), offer_price=D(900))
        en = self.section()['cards'][0]['wa_href']
        self.assertTrue(en.startswith('https://wa.me/966566331262?text='))
        self.assertIn('Platinum%20checkup', en)
        self.assertIn('offer%20price%20SAR%20900', en)
        ar = self.section('ar')['cards'][0]['wa_href']
        self.assertIn('%D8%A7%D9%84%D8%A8%D9%84%D8%A7%D8%AA%D9%8A%D9%86%D9%8A%D8%A9', ar)  # the Arabic title

    def test_plain_message_without_offer(self):
        make_package('Gold', 'ذهب')
        self.assertTrue(self.section()['cards'][0]['wa_href'].endswith('Gold%20package.'))

    def test_package_number_overrides_default_and_no_number_hides_button(self):
        make_package(whatsapp_number='0500000000')
        self.assertIn('wa.me/966500000000', self.section()['cards'][0]['wa_href'])
        cache.clear()
        HealthPackage.objects.update(whatsapp_number='')
        InfoSlot.objects.all().delete()
        self.assertIsNone(self.section()['cards'][0]['wa_href'])
        self.assertNotIn('pk-enquire', self.html())

    def test_more_details_link_can_be_switched_off(self):
        make_package(slug='gold')
        with mock.patch.object(packages_module, 'PACKAGES_PAGE_ENABLED', False):
            self.assertIsNone(self.section()['cards'][0]['navigate_url'])
        cache.clear()
        with mock.patch.object(packages_module, 'PACKAGES_PAGE_ENABLED', True):
            self.assertEqual(self.section()['cards'][0]['navigate_url'], '/packages/#gold')
            self.assertEqual(self.section('ar')['cards'][0]['navigate_url'], '/ar/packages/#gold')

    def test_view_button_on_every_card_and_flyer_falls_back(self):
        p = make_package()
        html = self.html()
        self.assertIn('pk-view"', html)  # View is on every card
        self.assertNotIn('data-ad-src', html)
        p.ad_image_en.save('f.png', SimpleUploadedFile('f.png', png_bytes((900, 1200))), save=False)
        p.save()
        self.assertIn('data-ad-src', self.html())
        self.assertIsNotNone(self.section('ar')['cards'][0]['flyer'])  # Arabic falls back to the English flyer
        for w in (640, 1200):
            self.assertTrue((PK_MEDIA / 'packages' / f'{p.slug}-en-{w}.webp').exists())

    def test_all_cards_in_initial_html_and_first_is_active(self):
        for i in range(4):
            make_package(f'P{i}', f'ب{i}', sort_order=i)
        html = self.html()
        self.assertEqual(html.count('<li class="pk-card'), 4)
        self.assertEqual(html.count('is-active'), 1)

    def test_cache_cleared_by_changes_and_warm_cache_has_no_package_queries(self):
        p = make_package()
        self.section()
        with self.assertNumQueries(0):
            self.section()
        p.title_en = 'Renamed'
        p.save()
        self.assertEqual(self.section()['cards'][0]['title'], 'Renamed')
        PackageTest.objects.create(package=p, name_en='New test', sort_order=9)
        self.assertIn('New test', self.section()['cards'][0]['tests'])
        InfoSlot.objects.filter(key='phone').update(value='+966 50 111 2222')
        InfoSlot.objects.get(key='phone').save()
        self.assertIn('966501112222', self.section()['cards'][0]['wa_href'])

    def test_cold_cache_queries(self):
        make_package()
        cache.clear()
        with self.assertNumQueries(3):  # packages, tests, default number
            self.section()

    def test_database_error_omits_section(self):
        with mock.patch.object(packages_module, '_raw', side_effect=DatabaseError):
            self.assertIsNone(self.section())

    def test_slug_generated_and_unique(self):
        a = make_package('Gold checkup')
        b = make_package('Gold checkup', 'ذهب2')
        self.assertEqual(a.slug, 'gold-checkup')
        self.assertEqual(b.slug, 'gold-checkup-2')

    def test_no_reduced_motion_override(self):
        css = (Path(__file__).parent / 'static' / 'css' / 'packages.css').read_text(encoding='utf-8')
        self.assertNotIn('@media (prefers-reduced-motion', css)


@override_settings(MEDIA_ROOT=PK_MEDIA)
class PackageModelTests(TestCase):
    def pk(self, **kw):
        base = dict(title_en='A', title_ar='أ', subtitle_en='s', subtitle_ar='ص')
        return HealthPackage(**{**base, **kw})

    def test_active_requires_arabic(self):
        with self.assertRaises(ValidationError) as e:
            self.pk(title_ar='', subtitle_ar='').full_clean()
        self.assertIn('title_ar', e.exception.message_dict)
        self.pk(title_ar='', subtitle_ar='', is_active=False).full_clean()

    def test_price_rules(self):
        for kw in (dict(actual_price=D(-1)), dict(offer_price=D(10)),
                   dict(actual_price=D(100), offer_price=D(100)),
                   dict(actual_price=D(100), offer_price=D(-5))):
            with self.assertRaises(ValidationError, msg=str(kw)):
                self.pk(**kw).full_clean()
        self.pk(actual_price=D(100), offer_price=D(80)).full_clean()

    def test_date_order(self):
        with self.assertRaises(ValidationError):
            self.pk(actual_price=D(100), offer_price=D(80), offer_valid_from=date(2027, 2, 2),
                    offer_valid_until=date(2027, 2, 1)).full_clean()

    def test_whatsapp_normalised_and_rejected(self):
        p = self.pk(whatsapp_number='050 000 0000')
        p.full_clean()
        self.assertEqual(p.whatsapp_number, '966500000000')
        with self.assertRaises(ValidationError):
            self.pk(whatsapp_number='abc').full_clean()

    def test_ad_image_validation(self):
        from .models import validate_package_ad
        with self.assertRaises(ValidationError):
            validate_package_ad(SimpleUploadedFile('s.png', png_bytes((300, 300))))
        with self.assertRaises(ValidationError):
            validate_package_ad(SimpleUploadedFile('s.png', b'not an image'))
        validate_package_ad(SimpleUploadedFile('s.png', png_bytes((900, 900))))

    def test_files_removed_on_delete(self):
        p = self.pk()
        p.ad_image_en.save('f.png', SimpleUploadedFile('f.png', png_bytes((900, 1200))), save=False)
        p.save()
        stem = PK_MEDIA / 'packages' / f'{p.slug}-en-640.webp'
        self.assertTrue(stem.exists())
        p.delete()
        self.assertFalse(stem.exists())


class PackagesAdminTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client.force_login(get_user_model().objects.create_superuser('admin', 'a@example.com', 'x'))

    def test_pages_load(self):
        p = HealthPackage.objects.first()
        for name, args in (('landingpage_healthpackage_changelist', ()), ('landingpage_healthpackage_add', ()),
                           ('landingpage_healthpackage_change', (p.pk,))):
            self.assertEqual(self.client.get(reverse(f'admin:{name}', args=args)).status_code, 200, name)

    def test_seed_is_inactive_placeholders(self):
        self.assertEqual(HealthPackage.objects.filter(is_active=True).count(), 0)
        self.assertEqual(HealthPackage.objects.count(), 5)


# ---------------------------------------------------------------- Departments ("Our Medical Services")
from . import departments as departments_module  # noqa: E402
from .departments import get_departments_section  # noqa: E402

DP_MEDIA = Path(tempfile.mkdtemp(prefix='dp-media-'))


@override_settings(MEDIA_ROOT=DP_MEDIA)
class DepartmentsSectionTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(DP_MEDIA, ignore_errors=True)

    def setUp(self):
        cache.clear()

    def card_names(self, lang='en'):
        s = get_departments_section(lang, UI[lang])
        return [c['name'] for c in s['cards']]

    def test_seeded_cards_in_order_and_doctor_only_departments_hidden(self):
        names = self.card_names()
        self.assertEqual(names[:3], ['Urgent care & observation', 'Pharmacy & opticals', 'Laboratory & checkups'])
        self.assertIn('Dental Health', names)
        for hidden in ('Senior Medicine Specialist', 'General Physician', 'Pathologist'):
            self.assertNotIn(hidden, names)

    def test_heading_and_no_makkah_place_text(self):
        for url, heading in (('/', 'Our Medical Services'), ('/ar/', 'خدماتنا الطبية')):
            html = self.client.get(url).content.decode()
            self.assertIn(f'>{heading}</h2>', html)
            self.assertIn('id="services"', html)
            self.assertNotIn('in Makkah', html)
            self.assertNotIn('المكرمة', html)
        self.assertIn('Riyadh', self.client.get('/').content.decode())

    def test_card_shows_name_main_description_and_more_details_only(self):
        d = Department.objects.get(slug='dental-health')
        d.sub_description_en = 'SECRET PARAGRAPH ONE\n\nSECRET PARAGRAPH TWO'
        d.whatsapp_number = '966511111111'
        d.save()
        cache.clear()
        html = self.client.get('/').content.decode()
        self.assertIn('Dental Health', html)
        self.assertIn(d.main_description_en, html)
        self.assertIn('href="/departments/dental-health/"', html)
        self.assertIn('More details', html)
        self.assertNotIn('SECRET PARAGRAPH', html)
        self.assertNotIn('966511111111', html)
        self.assertNotIn('departments/originals', html)

    def test_arabic_page_uses_arabic_text_and_prefix(self):
        html = self.client.get('/ar/').content.decode()
        self.assertIn('href="/ar/departments/dental-health/"', html)
        self.assertIn('مزيد من التفاصيل', html)
        self.assertEqual(self.card_names('ar')[0], 'الرعاية العاجلة والمراقبة')

    def test_more_details_link_switch(self):
        with mock.patch.object(departments_module, 'DEPARTMENT_PAGES_ENABLED', False):
            cache.clear()
            html = self.client.get('/').content.decode()
        self.assertNotIn('class="dp-more"', html)
        self.assertNotIn('/departments/', html)

    def test_accent_explicit_and_by_position(self):
        cards = get_departments_section('en', UI['en'])['cards']
        self.assertEqual([c['accent'] for c in cards[:4]], ['green', 'blue', 'orange', 'purple'])
        d = Department.objects.get(slug='general-medicine')
        d.accent = 'rose'
        d.save()
        cards = get_departments_section('en', UI['en'])['cards']
        self.assertEqual(cards[3]['accent'], 'rose')

    def test_all_cards_in_html_with_h3_and_slider_hooks(self):
        s = get_departments_section('en', UI['en'])
        html = self.client.get('/').content.decode()
        self.assertEqual(html.count('<li class="dp-card'), s['count'])
        self.assertEqual(html.count('class="dp-card-title"'), s['count'])
        for hook in ('data-slider', 'data-track', 'data-prev', 'data-next', 'data-viewall'):
            self.assertIn(hook, html)

    def test_inactive_card_flag_and_cache_invalidation(self):
        before = self.card_names()
        d = Department.objects.get(slug='pediatrics')
        d.show_in_services = False
        d.save()
        self.assertEqual(len(self.card_names()), len(before) - 1)
        self.assertNotIn('Pediatrics', self.card_names())

    def test_nothing_to_show_omits_the_section(self):
        Department.objects.update(show_in_services=False)
        cache.clear()
        self.assertIsNone(get_departments_section('en', UI['en']))
        self.assertNotIn('class="dp-section"', self.client.get('/').content.decode())

    def test_database_error_omits_the_section(self):
        cache.clear()
        with mock.patch.object(departments_module, '_raw', side_effect=DatabaseError('boom')):
            self.assertIsNone(get_departments_section('en', UI['en']))

    def test_whatsapp_own_then_default_not_rendered(self):
        InfoSlot.objects.filter(key='whatsapp').delete()
        InfoSlot.objects.update_or_create(key='phone', defaults={'value': '+966 56 633 1262', 'order': 4})
        d = Department.objects.get(slug='dental-health')
        d.whatsapp_number = '0500000000'
        d.save()
        self.assertEqual(d.whatsapp_number, '966500000000')
        cards = {c['slug']: c for c in get_departments_section('en', UI['en'])['cards']}
        self.assertEqual(cards['dental-health']['whatsapp'], '966500000000')
        self.assertEqual(cards['orthopedic']['whatsapp'], '966566331262')

    def test_old_site_services_are_gone(self):
        from .views import SITE
        self.assertNotIn('services', SITE)
        html = self.client.get('/').content.decode()
        section = html[html.index('<section id="services"'):]
        section = section[:section.index('</section>')]
        self.assertNotIn('TODO', section)

    def test_riyadh_location_data(self):
        from .views import SITE
        self.assertEqual((SITE['city'], SITE['region']), ('Riyadh', 'Riyadh Province'))
        html = self.client.get('/').content.decode()
        self.assertIn('"addressLocality": "Riyadh"', html)
        self.assertIn('Polyclinic in Riyadh', html)


@override_settings(MEDIA_ROOT=DP_MEDIA)
class DepartmentModelTests(TestCase):
    def dept(self, **kw):
        base = dict(name_en='Cardiology', name_ar='القلب', main_description_en='Heart care.', main_description_ar='رعاية القلب.')
        return Department(**{**base, **kw})

    def test_card_fields_required_when_shown(self):
        for field in ('name_ar', 'main_description_en', 'main_description_ar'):
            with self.assertRaises(ValidationError, msg=field) as e:
                self.dept(**{field: ''}).full_clean()
            self.assertIn(field, e.exception.message_dict)
        self.dept(name_ar='', main_description_en='', main_description_ar='', show_in_services=False).full_clean()

    def test_slug_unique_on_collision(self):
        a = self.dept(); a.save()
        b = self.dept(); b.save()
        self.assertEqual((a.slug, b.slug), ('cardiology', 'cardiology-2'))
        a.name_en = 'Renamed'
        a.save()
        self.assertEqual(a.slug, 'cardiology')            # an existing slug never changes on rename

    def test_whatsapp_normalised_and_rejected(self):
        d = self.dept(whatsapp_number='050 000 0000')
        d.full_clean()
        self.assertEqual(d.whatsapp_number, '966500000000')
        with self.assertRaises(ValidationError):
            self.dept(whatsapp_number='abc').full_clean()

    def test_sub_paragraphs(self):
        d = self.dept(sub_description_en='One  line.\r\n\r\n\r\nTwo\nlines.\n\n  \n\nThree.', sub_description_ar='')
        self.assertEqual(d.sub_paragraphs('en'), ['One line.', 'Two lines.', 'Three.'])
        self.assertEqual(d.sub_paragraphs('ar'), ['One line.', 'Two lines.', 'Three.'])   # falls back to English
        d.sub_description_ar = 'فقرة'
        self.assertEqual(d.sub_paragraphs('ar'), ['فقرة'])
        self.assertEqual(self.dept().sub_paragraphs('en'), [])

    def test_image_validation_and_alt_rule(self):
        from .models import validate_department_image
        with self.assertRaises(ValidationError):
            validate_department_image(SimpleUploadedFile('s.png', png_bytes((900, 600))))
        with self.assertRaises(ValidationError):
            validate_department_image(SimpleUploadedFile('s.png', b'not an image'))
        validate_department_image(SimpleUploadedFile('s.png', png_bytes((1300, 600))))
        d = self.dept()
        d.image.save('f.png', SimpleUploadedFile('f.png', png_bytes((1300, 600))), save=False)
        with self.assertRaises(ValidationError) as e:
            d.full_clean()
        self.assertIn('image_alt_en', e.exception.message_dict)

    def test_image_variants_created_replaced_and_removed(self):
        d = self.dept(image_alt_en='Cardiology room')
        d.image.save('f.png', SimpleUploadedFile('f.png', png_bytes((1700, 900))), save=False)
        d.save()
        base = DP_MEDIA / 'departments' / d.slug
        for w in (800, 1600):
            for ext in ('webp', 'jpg'):
                self.assertTrue(Path(f'{base}-{w}.{ext}').exists(), f'{w}.{ext}')
        self.assertIn(f'departments/{d.slug}-1600.webp', d.image_urls()['webp_large'])
        d.image = ''
        d.save()
        self.assertFalse(Path(f'{base}-800.webp').exists())
        d.image.save('g.png', SimpleUploadedFile('g.png', png_bytes((1700, 900))), save=False)
        d.save()
        self.assertTrue(Path(f'{base}-800.webp').exists())
        d.delete()
        self.assertFalse(Path(f'{base}-800.webp').exists())


class DepartmentAdminTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client.force_login(get_user_model().objects.create_superuser('admin', 'a@example.com', 'x'))

    def test_pages_load(self):
        d = Department.objects.get(slug='dental-health')
        self.assertEqual(self.client.get('/admin/landingpage/department/').status_code, 200)
        self.assertEqual(self.client.get(f'/admin/landingpage/department/{d.pk}/change/').status_code, 200)
        self.assertEqual(self.client.get('/admin/landingpage/department/add/').status_code, 200)

    def test_change_form_has_fieldsets(self):
        d = Department.objects.get(slug='dental-health')
        html = self.client.get(f'/admin/landingpage/department/{d.pk}/change/').content.decode()
        for text in ('Card on the home page', 'Department page (coming later)', 'Contact', 'show_in_services', 'sub_description_en'):
            self.assertIn(text, html)


# --- Clinic gallery ---
from .gallery import get_gallery_section  # noqa: E402
from .models import ClinicPhoto, ClinicPhotoTag, validate_gallery_image  # noqa: E402
from django.db.models import ProtectedError  # noqa: E402

GL_MEDIA = Path(tempfile.mkdtemp(prefix='gl-media-'))


def photo_file(name='p.jpg', size=(1300, 800), fmt='JPEG'):
    buf = io.BytesIO()
    Image.new('RGB', size, (30, 120, 140)).save(buf, fmt)
    return SimpleUploadedFile(name, buf.getvalue())


def make_photo(tag='reception', alt='Reception desk', alt_ar='مكتب الاستقبال', **kw):
    p = ClinicPhoto(image=photo_file(), tag=ClinicPhotoTag.objects.get(slug=tag), alt_en=alt, alt_ar=alt_ar, **kw)
    p.save()
    return p


@override_settings(MEDIA_ROOT=GL_MEDIA)
class GalleryTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(GL_MEDIA, ignore_errors=True)

    def setUp(self):
        cache.clear()

    def section(self, lang='en'):
        return get_gallery_section(lang, UI[lang])

    # model
    def test_starter_tags_seeded_and_no_photos(self):
        self.assertTrue(ClinicPhotoTag.objects.filter(slug='reception').exists())
        self.assertEqual(ClinicPhoto.objects.count(), 0)
        self.assertIsNone(self.section())

    def test_validator(self):
        for f, msg in ((photo_file(size=(900, 600)), 'too narrow'), (photo_file(size=(1300, 1600)), 'landscape'),
                       (SimpleUploadedFile('x.png', b'not an image'), 'PNG, JPG or WebP')):
            with self.assertRaisesMessage(ValidationError, msg):
                validate_gallery_image(f)
        big = photo_file()
        big.size = 4 * 1024 * 1024
        with self.assertRaisesMessage(ValidationError, '3 MB'):
            validate_gallery_image(big)
        validate_gallery_image(photo_file(fmt='PNG'))

    def test_variants_created_replaced_and_deleted(self):
        p = make_photo()
        stems = [f'{p.image_stem()}-{w}' for w in (640, 1280)]
        self.assertTrue(all(Path(f'{s}.{e}').exists() for s in stems for e in ('webp', 'jpg')))
        old_original = p.image.name
        p.tag = ClinicPhotoTag.objects.get(slug='laboratory')
        p.save()
        self.assertFalse(Path(f'{stems[0]}.webp').exists())
        self.assertTrue(Path(f'{p.image_stem()}-640.webp').exists())
        new = [f'{p.image_stem()}-{w}' for w in (640, 1280)]
        p.image.save('q.jpg', photo_file('q.jpg'), save=False)
        p.save()
        self.assertFalse(Path(settings_media(old_original)).exists())
        p.delete()
        self.assertFalse(any(Path(f'{s}.{e}').exists() for s in new for e in ('webp', 'jpg')))

    def test_tag_protect_and_unique_slug(self):
        make_photo()
        with self.assertRaises(ProtectedError):
            ClinicPhotoTag.objects.get(slug='reception').delete()
        a = ClinicPhotoTag.objects.create(name_en='Reception', name_ar='س')
        self.assertEqual(a.slug, 'reception-2')

    def test_alt_ar_required_when_active(self):
        p = ClinicPhoto(tag=ClinicPhotoTag.objects.get(slug='reception'), alt_en='x', is_active=True)
        with self.assertRaises(ValidationError) as ctx:
            p.clean()
        self.assertIn('alt_ar', ctx.exception.message_dict)
        p.is_active = False
        p.clean()

    # builder
    def test_order_featured_first_and_inactive_hidden(self):
        make_photo(alt='A', sort_order=1)
        make_photo(alt='B', sort_order=2, featured=True)
        make_photo(alt='C', sort_order=3, is_active=False)
        s = self.section()
        self.assertEqual([p['alt'] for p in s['photos']], ['B', 'A'])
        self.assertEqual(s['count'], 2)
        self.assertFalse(s['slider'])

    def test_language_text_and_fallback(self):
        make_photo(alt='Reception desk', alt_ar='مكتب الاستقبال')
        self.assertEqual(self.section('ar')['photos'][0]['tag'], 'الاستقبال')
        self.assertEqual(self.section('en')['photos'][0]['tag'], 'Reception')
        self.assertEqual(self.section('ar')['photos'][0]['alt'], 'مكتب الاستقبال')

    def test_cache_cleared_on_photo_and_tag_change(self):
        p = make_photo()
        self.assertEqual(self.section()['photos'][0]['tag'], 'Reception')
        t = p.tag
        t.name_en = 'Front desk'
        t.save()
        self.assertEqual(self.section()['photos'][0]['tag'], 'Front desk')
        p.is_active = False
        p.save()
        self.assertIsNone(self.section())

    def test_missing_file_skipped_and_database_error(self):
        p = make_photo()
        Path(f'{p.image_stem()}-640.webp').unlink()
        self.assertIsNone(self.section())
        cache.clear()
        with mock.patch('landingpage.gallery._raw', side_effect=DatabaseError):
            self.assertIsNone(self.section())

    def test_slider_from_four_photos(self):
        for i in range(3):
            make_photo(alt=f'P{i}')
        self.assertFalse(self.section()['slider'])
        make_photo(alt='P3')
        self.assertTrue(self.section()['slider'])

    # page
    def test_page_hidden_without_photos_and_about_gone(self):
        for url in ('/', '/ar/'):
            html = self.client.get(url).content.decode()
            self.assertNotIn('class="gl-section"', html)
            self.assertNotIn('About Safa Makkah', html)
            self.assertNotIn('polyclinic-2-reception.jpg', html)

    def test_page_markup_static_en_and_ar(self):
        for i in range(3):
            make_photo(alt=f'P{i}', alt_ar=f'ص{i}')
        en = self.client.get('/').content.decode()
        self.assertIn('id="about"', en)
        self.assertEqual(en.count('id="about"'), 1)
        self.assertIn('>A welcoming space for care.</h2>', en)
        self.assertIn('gl-n3', en)
        self.assertNotIn('data-slider data-mode', en)
        self.assertIn('class="gl-tag">Reception<', en)
        self.assertIn('loading="lazy"', en)
        self.assertNotIn('TODO', en[en.index('gl-section'):en.index('</section>', en.index('gl-section'))])
        ar = self.client.get('/ar/').content.decode()
        self.assertIn('مساحة مرحّبة للرعاية.', ar)
        self.assertIn('class="gl-tag">الاستقبال<', ar)

    def test_page_markup_slider(self):
        for i in range(4):
            make_photo(alt=f'P{i}')
        html = self.client.get('/').content.decode()
        sec = html[html.index('class="gl-section"'):]
        self.assertIn('data-slider', sec[:200])
        self.assertIn('data-viewall', sec)
        self.assertEqual(sec[:sec.index('</section>')].count('data-card'), 4)
        self.assertIn('js/slider.js', html)


def settings_media(name):
    return str(GL_MEDIA / name)


@override_settings(MEDIA_ROOT=GL_MEDIA)
class GalleryAdminTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client.force_login(get_user_model().objects.create_superuser('gadmin', 'g@example.com', 'x'))

    def test_pages_load_and_add_photo(self):
        for path in ('clinicphoto/', 'clinicphoto/add/', 'clinicphototag/', 'clinicphototag/add/'):
            self.assertEqual(self.client.get(f'/admin/landingpage/{path}').status_code, 200)
        tag = ClinicPhotoTag.objects.get(slug='pharmacy')
        r = self.client.post('/admin/landingpage/clinicphoto/add/', {
            'image': photo_file(), 'tag': tag.pk, 'alt_en': 'Pharmacy counter', 'alt_ar': 'ص',
            'title_en': '', 'title_ar': '', 'is_active': 'on', 'sort_order': 0})
        self.assertEqual(r.status_code, 302)
        p = ClinicPhoto.objects.get()
        self.assertTrue(Path(f'{p.image_stem()}-640.webp').exists())
        self.assertIn('<img', self.client.get('/admin/landingpage/clinicphoto/').content.decode())

    def test_only_superuser_deletes(self):
        staff = get_user_model().objects.create_user('gstaff', 'gs@example.com', 'x', is_staff=True)
        from django.contrib.auth.models import Permission
        staff.user_permissions.set(Permission.objects.filter(codename__in=('delete_clinicphoto', 'view_clinicphoto')))
        self.client.force_login(staff)
        p = make_photo()
        self.assertEqual(self.client.post(f'/admin/landingpage/clinicphoto/{p.pk}/delete/', {'post': 'yes'}).status_code, 403)
        self.assertTrue(ClinicPhoto.objects.filter(pk=p.pk).exists())


# --- Google reviews ---
from .models import GoogleReview, ReviewsSummary, validate_google_url  # noqa: E402
from .reviews import format_count, format_rating, get_reviews_section, star_fill_percent  # noqa: E402

GOOGLE_URL = 'https://g.page/r/example/review'


def make_review(name='Sara A.', rating=5, day=date(2026, 3, 12), text='Very kind doctors.', **kw):
    return GoogleReview.objects.create(author_name=name, rating=rating, review_date=day, text=text, **kw)


def set_summary(**kw):
    s = ReviewsSummary.get_solo()
    for k, v in kw.items():
        setattr(s, k, v)
    s.save()
    return s


class ReviewsFormatTests(TestCase):
    def test_count(self):
        for n, en in ((0, '0'), (742, '742'), (1000, '1k'), (1800, '1.8k'), (1950, '2k'), (2000, '2k'), (12340, '12.3k')):
            self.assertEqual(format_count(n, 'en'), en)
        self.assertEqual(format_count(1800, 'ar'), '١٫٨ ألف')
        self.assertEqual(format_count(742, 'ar'), '٧٤٢')

    def test_rating_and_fill(self):
        self.assertEqual(format_rating(3.9, 'en'), '3.9')
        self.assertEqual(format_rating('4', 'en'), '4.0')
        self.assertEqual(format_rating('3.9', 'ar'), '٣٫٩')
        self.assertEqual(star_fill_percent('3.9'), 78.0)


class ReviewsModelTests(TestCase):
    def test_review_rules(self):
        good = dict(author_name='A', rating=4, review_date=date(2026, 1, 1), text='ok')
        GoogleReview(**good).full_clean()
        for field, value in (('rating', 6), ('rating', 0), ('author_name', '  '), ('text', ''),
                             ('review_date', date(2999, 1, 1)), ('text', 'x' * 801)):
            with self.assertRaises(ValidationError, msg=f'{field}={value!r}'):
                GoogleReview(**{**good, field: value}).full_clean()

    def test_summary_singleton_and_pairing(self):
        a, b = ReviewsSummary(rating='3.9', review_count=10), ReviewsSummary(rating='4.0', review_count=20)
        a.save()
        b.save()
        self.assertEqual(ReviewsSummary.objects.count(), 1)
        self.assertEqual(ReviewsSummary.get_solo().review_count, 20)
        for kw in ({'rating': '3.9'}, {'review_count': 5}):
            with self.assertRaises(ValidationError):
                ReviewsSummary(**kw).full_clean()
        ReviewsSummary().full_clean()
        with self.assertRaises(ValidationError):
            ReviewsSummary(rating='5.5', review_count=1).full_clean()

    def test_google_url(self):
        for ok in (GOOGLE_URL, 'https://www.google.com/maps?cid=1', 'https://maps.app.goo.gl/x', 'https://search.google.com/local/reviews?placeid=a'):
            validate_google_url(ok)
        for bad in ('http://g.page/x', 'https://google.com.evil.example/x', 'https://evilgoogle.com/x', 'https://example.com', 'javascript:alert(1)'):
            with self.assertRaises(ValidationError, msg=bad):
                validate_google_url(bad)


class ReviewsSectionTests(TestCase):
    def setUp(self):
        cache.clear()

    def section(self, lang='en'):
        return get_reviews_section(lang, UI[lang])

    def test_seeded_summary_row_and_no_reviews(self):
        self.assertTrue(ReviewsSummary.objects.filter(pk=1).exists())
        self.assertIsNone(self.section())
        html = self.client.get('/').content.decode()
        self.assertNotIn('class="rv-section"', html)
        self.assertNotIn('TODO Patient', html)
        self.assertNotIn('What Our Patients Say', html)

    def test_database_error(self):
        with mock.patch('landingpage.reviews._raw', side_effect=DatabaseError):
            self.assertIsNone(self.section())

    def test_order_and_inactive(self):
        make_review('Old', day=date(2025, 1, 1))
        make_review('New', day=date(2026, 1, 1))
        make_review('Hidden', is_active=False)
        names = [r['name'] for r in self.section()['reviews']]
        self.assertEqual(names, ['New', 'Old'])   # same sort_order: newest first
        make_review('Pinned', day=date(2020, 1, 1), sort_order=-1 + 1)
        GoogleReview.objects.exclude(author_name='Pinned').update(sort_order=5)
        cache.clear()
        self.assertEqual([r['name'] for r in self.section()['reviews']], ['Pinned', 'New', 'Old'])

    def test_summary_text_links_and_hiding(self):
        make_review()
        s = self.section()
        self.assertIsNone(s['summary'])
        self.assertEqual(s['links'], {'google': None, 'write': None})
        set_summary(rating='3.9', review_count=1800, google_reviews_url=GOOGLE_URL)
        s = self.section()
        self.assertEqual(s['summary']['text'], '3.9 out of 5 · 1.8k Google reviews')
        self.assertEqual(s['summary']['rest'], 'out of 5 · 1.8k Google reviews')
        self.assertEqual(s['summary']['fill'], 78.0)
        self.assertEqual(s['links'], {'google': GOOGLE_URL, 'write': None})
        set_summary(rating='4.0', review_count=1)
        self.assertEqual(self.section()['summary']['text'], '4.0 out of 5 · 1 Google review')
        ar = self.section('ar')['summary']['text']
        self.assertIn('٤٫٠', ar)
        self.assertIn('Google', ar)

    def test_dates_and_labels(self):
        make_review(day=date(2026, 3, 12))
        self.assertEqual(self.section()['reviews'][0]['date'], '12 Mar 2026')
        self.assertEqual(self.section()['reviews'][0]['rating_label'], 'Rated 5 out of 5')
        self.assertEqual(self.section('ar')['reviews'][0]['date'], '١٢ مارس ٢٠٢٦')

    def test_cache_cleared_by_either_model(self):
        r = make_review()
        self.assertEqual(self.section()['count'], 1)
        r.is_active = False
        r.save()
        self.assertIsNone(self.section())
        r.is_active = True
        r.save()
        self.assertIsNone(self.section()['summary'])
        set_summary(rating='4.5', review_count=10)
        self.assertEqual(self.section()['summary']['rating'], '4.5')

    def test_markup_en_ar_and_safety(self):
        make_review(text='Great <script>alert(1)</script>\nSecond line', name='Mo <b>x</b>')
        set_summary(rating='3.9', review_count=1800, google_reviews_url=GOOGLE_URL, write_review_url='https://g.page/r/example/write')
        en = self.client.get('/').content.decode()
        self.assertEqual(en.count('id="testimonials"'), 1)
        self.assertIn('>What patients say</h2>', en)
        self.assertNotIn('<script>alert(1)</script>', en)
        self.assertIn('&lt;script&gt;', en)
        self.assertIn('<br>Second line', en)
        self.assertIn('<strong>3.9</strong> out of 5', en)
        self.assertIn(f'href="{GOOGLE_URL}" target="_blank" rel="noopener noreferrer"', en)
        self.assertIn('Write a review', en)
        self.assertIn('datetime="2026-03-12"', en)
        self.assertIn('aria-label="Rated 5 out of 5"', en)
        self.assertNotIn('aggregateRating', en)
        self.assertNotIn('"@type": "Review"', en)
        sec = en[en.index('class="rv-section"'):en.index('</section>', en.index('class="rv-section"'))]
        self.assertNotIn('TODO', sec)
        self.assertNotIn('data-slider', sec)
        ar = self.client.get('/ar/').content.decode()
        self.assertIn('>ماذا يقول مرضانا</h2>', ar)
        self.assertIn('اقرأ تقييماتنا على Google', ar)

    def test_no_google_link_when_blank_and_slider_from_four(self):
        for i in range(3):
            make_review(f'N{i}')
        html = self.client.get('/').content.decode()
        self.assertNotIn('rv-google', html)
        self.assertIn('rv-n3', html)
        make_review('N3')
        html = self.client.get('/').content.decode()
        sec = html[html.index('class="rv-section"'):]
        self.assertIn('data-slider', sec[:300])
        self.assertIn('data-viewall', sec)
        self.assertEqual(sec[:sec.index('</section>')].count('data-card'), 4)
        self.assertIn('js/slider.js', html)


class ReviewsAdminTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client.force_login(get_user_model().objects.create_superuser('radmin', 'r@example.com', 'x'))

    def test_pages_and_add_review(self):
        for path in ('googlereview/', 'googlereview/add/', 'reviewssummary/'):
            self.assertEqual(self.client.get(f'/admin/landingpage/{path}').status_code, 200)
        r = self.client.post('/admin/landingpage/googlereview/add/', {
            'author_name': 'Huda', 'rating': 5, 'review_date': '2026-02-01', 'text': 'Wonderful', 'is_active': 'on', 'sort_order': 0})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(GoogleReview.objects.get().author_name, 'Huda')
        self.assertIn('★★★★★', self.client.get('/admin/landingpage/googlereview/').content.decode())

    def test_summary_add_once_no_delete_and_validation(self):
        self.assertEqual(self.client.get('/admin/landingpage/reviewssummary/add/').status_code, 403)
        r = self.client.post('/admin/landingpage/reviewssummary/1/change/', {'rating': '3.9', 'review_count': '', 'google_reviews_url': '', 'write_review_url': ''})
        self.assertEqual(r.status_code, 200)
        self.assertIn('Fill in both', r.content.decode())
        self.assertEqual(self.client.post('/admin/landingpage/reviewssummary/1/delete/', {'post': 'yes'}).status_code, 403)
        r = self.client.post('/admin/landingpage/reviewssummary/1/change/', {'rating': '3.9', 'review_count': '1800', 'google_reviews_url': GOOGLE_URL, 'write_review_url': ''})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(ReviewsSummary.get_solo().review_count, 1800)

    def test_stale_warning_and_delete_permission(self):
        s = set_summary(rating='3.9', review_count=10)
        ReviewsSummary.objects.filter(pk=1).update(updated_at=s.updated_at.replace(year=2020))
        self.assertIn('last edited more than 90 days ago', self.client.get('/admin/landingpage/reviewssummary/1/change/').content.decode())
        staff = get_user_model().objects.create_user('rstaff', 'rs@example.com', 'x', is_staff=True)
        from django.contrib.auth.models import Permission
        staff.user_permissions.set(Permission.objects.filter(codename__in=('delete_googlereview', 'view_googlereview')))
        self.client.force_login(staff)
        rv = make_review()
        self.assertEqual(self.client.post(f'/admin/landingpage/googlereview/{rv.pk}/delete/', {'post': 'yes'}).status_code, 403)


# --- FAQ ---
import json  # noqa: E402

from .faq import faq_jsonld, get_faq_section, paragraphs  # noqa: E402
from .models import FaqItem  # noqa: E402


def make_faq(q='Q?', a='An answer.', q_ar='', a_ar='', **kw):
    return FaqItem.objects.create(question_en=q, answer_en=a, question_ar=q_ar, answer_ar=a_ar, **kw)


def jsonld_types(html):
    out = []
    for raw in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S):
        out.append(json.loads(raw))
    return out


class FaqModelAndSeedTests(TestCase):
    def test_seed_six_reference_questions(self):
        items = list(FaqItem.objects.all())
        self.assertEqual(len(items), 6)
        self.assertEqual(items[0].question_en, 'Do I need an appointment?')
        self.assertEqual(items[0].answer_en, 'Walk-ins are welcome during opening hours. For a specific doctor, please confirm availability on WhatsApp first.')
        self.assertEqual([i.is_active for i in items], [True, False, False, True, True, False])
        for i in items:
            self.assertNotIn('TODO', i.answer_en + i.answer_ar)
            if i.is_active:
                self.assertTrue(i.question_ar and i.answer_ar)

    def test_clean_rules(self):
        FaqItem(question_en='Q?', answer_en='A').full_clean()
        FaqItem(question_en='Q?', answer_en='', is_active=False).full_clean()   # an inactive draft may lack an answer
        for kw in ({'question_en': ' '}, {'answer_en': ' '}, {'question_ar': 'س؟'}, {'answer_ar': 'ج'}, {'answer_en': 'x' * 1201}):
            with self.assertRaises(ValidationError, msg=str(kw)):
                FaqItem(**{'question_en': 'Q?', 'answer_en': 'A', **kw}).full_clean()
        item = FaqItem(question_en=' Q? ', answer_en=' A ')
        item.clean()
        self.assertEqual((item.question_en, item.answer_en), ('Q?', 'A'))


class FaqBuilderTests(TestCase):
    def setUp(self):
        cache.clear()
        FaqItem.objects.all().delete()

    def section(self, lang='en'):
        return get_faq_section(lang, UI[lang])

    def test_paragraphs(self):
        self.assertEqual(paragraphs('One\n\nTwo  words\nsame para'), ['One', 'Two words\nsame para'])
        self.assertEqual(paragraphs(''), [])
        self.assertEqual(paragraphs('a\r\n\r\nb'), ['a', 'b'])

    def test_none_when_empty_or_error(self):
        self.assertIsNone(self.section())
        make_faq(is_active=False)
        cache.clear()
        self.assertIsNone(self.section())
        with mock.patch('landingpage.faq._raw', side_effect=DatabaseError):
            cache.clear()
            self.assertIsNone(self.section())

    def test_order_inactive_and_arabic_never_falls_back(self):
        a = make_faq('A?', sort_order=2, q_ar='أ؟', a_ar='ج')
        make_faq('B?', sort_order=1)
        make_faq('Hidden?', is_active=False)
        self.assertEqual([i['question'] for i in self.section()['items']], ['B?', 'A?'])
        self.assertEqual([i['question'] for i in self.section('ar')['items']], ['أ؟'])
        self.assertEqual(self.section()['items'][1]['id'], a.pk)

    def test_cache_cleared(self):
        it = make_faq()
        self.assertEqual(self.section()['count'], 1)
        it.is_active = False
        it.save()
        self.assertIsNone(self.section())
        it.is_active = True
        it.save()
        self.assertEqual(self.section()['count'], 1)
        it.delete()
        self.assertIsNone(self.section())

    def test_jsonld_matches_visible_text(self):
        make_faq('Q1?', 'First para.\n\nSecond para.')
        sec = self.section()
        ld = faq_jsonld(sec)
        self.assertEqual(ld['@type'], 'FAQPage')
        self.assertEqual(ld['mainEntity'][0]['acceptedAnswer']['text'], 'First para. Second para.')
        self.assertIsNone(faq_jsonld(None))


class FaqPageTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_seeded_page_en_and_ar(self):
        en = self.client.get('/').content.decode()
        self.assertEqual(en.count('id="faq"'), 1)
        self.assertIn('>Before you visit.</h2>', en)
        self.assertIn('Good to know', en)
        self.assertNotIn('Frequently Asked Questions', en)
        sec = en[en.index('id="faq"'):en.index('</section>', en.index('id="faq"'))]
        self.assertNotIn('TODO', sec)
        self.assertEqual(sec.count('accordion-item'), 3)   # only the three seeded active items
        self.assertEqual(sec.count('aria-expanded="true"'), 1)
        self.assertIn('class="accordion-collapse collapse show"', sec)
        self.assertEqual(sec.count('accordion-collapse collapse"'), 2)
        ar = self.client.get('/ar/').content.decode()
        self.assertIn('>قبل زيارتك.</h2>', ar)
        self.assertIn('هل أحتاج إلى موعد؟', ar)
        self.assertNotIn('Do I need an appointment?', ar[ar.index('id="faq"'):ar.index('</section>', ar.index('id="faq"'))])

    def test_hidden_when_empty(self):
        FaqItem.objects.update(is_active=False)
        cache.clear()
        html = self.client.get('/').content.decode()
        self.assertNotIn('id="faq"', html)
        self.assertNotIn('FAQPage', html)

    def test_escaping_and_line_breaks(self):
        FaqItem.objects.all().delete()
        make_faq('Q <b>x</b>?', 'Hello <script>alert(1)</script>\nsecond line')
        html = self.client.get('/').content.decode()
        self.assertNotIn('<script>alert(1)</script>', html)
        self.assertIn('&lt;script&gt;', html)
        self.assertIn('<br>second line', html)

    def test_jsonld_same_as_visible_items_per_language(self):
        for lang, url in (('en', '/'), ('ar', '/ar/')):
            html = self.client.get(url).content.decode()
            faq = [b for b in jsonld_types(html) if b.get('@type') == 'FAQPage']
            self.assertEqual(len(faq), 1)
            sec = html[html.index('id="faq"'):html.index('</section>', html.index('id="faq"'))]
            self.assertEqual(len(faq[0]['mainEntity']), sec.count('accordion-item'))
        ar = [b for b in jsonld_types(self.client.get('/ar/').content.decode()) if b.get('@type') == 'FAQPage'][0]
        self.assertIn('هل أحتاج إلى موعد؟', ar['mainEntity'][0]['name'])

    def test_site_faq_data_removed(self):
        from .views import SITE
        self.assertNotIn('faq', SITE)


class FaqAdminTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client.force_login(get_user_model().objects.create_superuser('fadmin', 'f@example.com', 'x'))

    def test_pages_add_and_validation(self):
        for path in ('faqitem/', 'faqitem/add/'):
            self.assertEqual(self.client.get(f'/admin/landingpage/{path}').status_code, 200)
        r = self.client.post('/admin/landingpage/faqitem/add/', {'question_en': 'New?', 'answer_en': 'Yes.', 'question_ar': 'جديد؟', 'answer_ar': '',
                                                                   'is_active': 'on', 'sort_order': 9})
        self.assertEqual(r.status_code, 200)
        self.assertIn('Fill in both the Arabic question and answer', r.content.decode())
        r = self.client.post('/admin/landingpage/faqitem/add/', {'question_en': 'New?', 'answer_en': 'Yes.', 'question_ar': '', 'answer_ar': '',
                                                                   'is_active': 'on', 'sort_order': 9})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(FaqItem.objects.filter(question_en='New?').exists())

    def test_list_edit_of_inactive_blank_answer_row_is_allowed(self):
        item = FaqItem.objects.get(question_en='How do I receive my lab report?')
        n = FaqItem.objects.count()
        r = self.client.get('/admin/landingpage/faqitem/')
        self.assertEqual(r.status_code, 200)
        self.assertIn('How do I receive my lab report?', r.content.decode())
        self.assertEqual(FaqItem.objects.count(), n)
        item.sort_order = 50
        item.full_clean()

    def test_only_superuser_deletes(self):
        staff = get_user_model().objects.create_user('fstaff', 'fs@example.com', 'x', is_staff=True)
        from django.contrib.auth.models import Permission
        staff.user_permissions.set(Permission.objects.filter(codename__in=('delete_faqitem', 'view_faqitem')))
        self.client.force_login(staff)
        item = FaqItem.objects.first()
        self.assertEqual(self.client.post(f'/admin/landingpage/faqitem/{item.pk}/delete/', {'post': 'yes'}).status_code, 403)


# --- Contact section ---
from .contact import format_intl, get_contact_section, nap as contact_nap_data  # noqa: E402
from .models import ContactSettings  # noqa: E402


def set_slot(key, value='', enabled=True, value_ar=''):
    InfoSlot.objects.update_or_create(key=key, defaults={'value': value, 'value_ar': value_ar, 'is_enabled': enabled})
    cache.clear()


class ContactModelTests(TestCase):
    def test_seeded_row_and_singleton(self):
        s = ContactSettings.get_solo()
        self.assertEqual(s.pk, 1)
        self.assertIn('Batha', s.area_en)
        self.assertEqual(s.maps_url, '')
        ContactSettings(area_en='A', area_ar='ا', address_en='x', address_ar='س').save()
        self.assertEqual(ContactSettings.objects.count(), 1)

    def test_clean_rules(self):
        base = dict(area_en='A', area_ar='ا', address_en='x', address_ar='س')
        ContactSettings(**base).full_clean()
        for kw in ({'latitude': Decimal('24.7')}, {'longitude': Decimal('46.7')}, {'latitude': Decimal('95'), 'longitude': Decimal('46')},
                   {'maps_url': 'https://example.com/map'}, {'directions_url': 'http://g.page/x'}, {'area_en': ''}, {'address_ar': ''}):
            with self.assertRaises(ValidationError, msg=str(kw)):
                ContactSettings(**{**base, **kw}).full_clean()
        ContactSettings(**base, latitude=Decimal('24.7'), longitude=Decimal('46.7'), maps_url='https://maps.app.goo.gl/abc').full_clean()


class ContactBuilderTests(TestCase):
    def setUp(self):
        cache.clear()

    def section(self, lang='en'):
        return get_contact_section(lang, UI[lang])

    def test_format_intl(self):
        self.assertEqual(format_intl('966566331262', 'en'), '+966 56 633 1262')
        self.assertEqual(format_intl('966566331262', 'ar'), '+٩٦٦ ٥٦ ٦٣٣ ١٢٦٢')
        self.assertEqual(format_intl('4915112345678', 'en'), '+4915112345678')

    def test_rows_come_from_info_strip(self):
        set_slot('phone', '011 404 0188 · 056 998 6270')
        set_slot('email', 'hello@example.com')
        set_slot('hours', '7 AM - 12 AM, every day')
        s = self.section()
        self.assertEqual([p['text'] for p in s['phone']], ['011 404 0188', '056 998 6270'])
        self.assertTrue(s['phone'][0]['href'].startswith('tel:+966'))
        self.assertEqual(s['email'][0]['href'], 'mailto:hello@example.com')
        self.assertEqual(s['hours'][0]['text'], '7 AM - 12 AM, every day')
        self.assertEqual(s['mail_to'], 'hello@example.com')

    def test_disabled_slot_row_skipped(self):
        set_slot('email', 'hello@example.com', enabled=False)
        self.assertEqual(self.section()['email'], [])

    def test_whatsapp_from_slot_else_phone(self):
        set_slot('whatsapp', '+966 56 184 1555')
        self.assertEqual(self.section()['whatsapp']['text'], '+966 56 184 1555')
        self.assertEqual(self.section()['wa_default'], '966561841555')
        InfoSlot.objects.filter(key='whatsapp').delete()
        set_slot('phone', '+966 56 633 1262')
        self.assertEqual(self.section()['wa_default'], '966566331262')
        self.assertIn('٩٦٦', self.section('ar')['whatsapp']['text'])

    def test_services_and_own_number(self):
        set_slot('whatsapp', '+966 56 184 1555')
        item = ServiceEnquiryItem.objects.get(name_en='New Iqama')
        item.whatsapp_number = '966555000111'
        item.save()
        by_name = {x['name']: x['number'] for x in self.section()['services']}
        self.assertEqual(by_name['New Iqama'], '966555000111')
        self.assertEqual(by_name['Doctor Consultation'], '966561841555')
        item.is_active = False
        item.save()
        self.assertNotIn('New Iqama', [x['name'] for x in self.section()['services']])

    def test_heading_area_directions_and_cache(self):
        s = self.section()
        self.assertEqual(s['heading'], 'Right here in Batha, Riyadh.')
        self.assertEqual(self.section('ar')['heading'], 'في قلب البطحاء، الرياض.')
        self.assertIsNone(s['directions_url'])
        c = ContactSettings.get_solo()
        c.latitude, c.longitude = Decimal('24.6'), Decimal('46.7')
        c.save()
        self.assertEqual(self.section()['directions_url'], 'https://www.google.com/maps/dir/?api=1&destination=24.600000,46.700000')
        c.directions_url = 'https://maps.app.goo.gl/own'
        c.save()
        self.assertEqual(self.section()['directions_url'], 'https://maps.app.goo.gl/own')
        c.maps_url = 'https://maps.app.goo.gl/map'
        c.area_en = 'Olaya, Riyadh'
        c.save()
        self.assertEqual(self.section()['maps_url'], 'https://maps.app.goo.gl/map')
        self.assertEqual(self.section()['heading'], 'Right here in Olaya, Riyadh.')

    def test_email_recipient_override_and_has_form(self):
        set_slot('email', 'slot@example.com')
        c = ContactSettings.get_solo()
        c.email_to = 'staff@example.com'
        c.save()
        self.assertEqual(self.section()['mail_to'], 'staff@example.com')
        self.assertTrue(self.section()['has_form'])

    def test_database_error_returns_minimal_section(self):
        with mock.patch('landingpage.contact._raw', side_effect=DatabaseError):
            s = self.section()
        self.assertFalse(s['has_form'])
        self.assertEqual(s['phone'], [])
        self.assertTrue(s['heading'])

    def test_nap(self):
        set_slot('phone', '+966 56 633 1262')
        n = contact_nap_data('en', UI['en'])
        self.assertEqual(n['phone_href'], '+966566331262')
        self.assertIn('Batha', n['address_en'])
        self.assertIsNone(n['geo'])


class ContactPageTests(TestCase):
    def setUp(self):
        cache.clear()
        set_slot('whatsapp', '+966 56 184 1555')
        set_slot('email', 'hello@example.com')

    def sec(self, url='/'):
        html = self.client.get(url).content.decode()
        i = html.index('id="contact"')
        return html, html[i:html.index('</section>', i)]

    def test_section_en_and_ar(self):
        html, en = self.sec()
        self.assertEqual(html.count('id="contact"'), 1)
        self.assertIn('>Request an appointment or enquiry.</h2>', en)
        self.assertIn('>Right here in Batha, Riyadh.</h2>', en)
        self.assertIn('This form prepares a WhatsApp message; it does not confirm an appointment.', en)
        self.assertNotIn('Contact and Find Us', html)
        self.assertNotIn('TODO', en)
        _, ar = self.sec('/ar/')
        self.assertIn('اطلب موعداً أو استفساراً.', ar)
        self.assertIn('في قلب البطحاء، الرياض.', ar)

    def test_form_has_no_server_endpoint(self):
        _, en = self.sec()
        form = en[en.index('<form'):en.index('</form>')]
        self.assertNotIn('action=', form)
        self.assertNotIn('csrfmiddlewaretoken', form)
        self.assertIn('href="https://wa.me/966561841555"', form)
        self.assertIn('href="mailto:hello@example.com"', form)
        self.assertIn('data-number="966561841555"', form)
        self.assertIn('<option value="Other"', form)
        self.assertIn('novalidate', form)

    def test_embedded_map_and_external_links_safe(self):
        c = ContactSettings.get_solo()
        c.maps_url = 'https://maps.app.goo.gl/map'
        c.directions_url = 'https://maps.app.goo.gl/dir'
        c.save()
        html, en = self.sec()
        self.assertEqual(html.count('<iframe'), 1)
        self.assertIn('src="https://maps.google.com/maps?q=Near+Batha+Metro+Station', en)
        for url in ('https://maps.app.goo.gl/map', 'https://maps.app.goo.gl/dir'):
            self.assertIn(f'href="{url}" target="_blank" rel="noopener noreferrer"', en)
        self.assertIn('Get directions', en)

    def test_directions_and_map_link_hidden_without_links(self):
        _, en = self.sec()
        self.assertNotIn('ct-directions', en)
        self.assertNotIn('ct-map-link', en)
        self.assertIn('class="ct-map ct-map-live"', en)

    def test_embed_prefers_coordinates(self):
        c = ContactSettings.get_solo()
        c.latitude, c.longitude = Decimal('24.6'), Decimal('46.7')
        c.save()
        self.assertIn('q=24.600000%2C46.700000', self.sec()[1])

    def test_rows_and_escaping(self):
        set_slot('phone', '011 404 0188 · 056 998 6270')
        c = ContactSettings.get_solo()
        c.address_en = 'Near <b>Metro</b>'
        c.save()
        _, en = self.sec()
        self.assertIn('href="tel:+966114040188"', en)
        self.assertIn('href="tel:+966569986270"', en)
        self.assertIn('Near &lt;b&gt;Metro&lt;/b&gt;', en)

    def test_form_hidden_without_any_number_or_email(self):
        InfoSlot.objects.filter(key__in=('phone', 'whatsapp', 'email')).delete()
        cache.clear()
        html, en = self.sec()
        self.assertNotIn('<form', en)
        self.assertNotIn('js/contact.js', html)
        self.assertIn('ct-title', en)

    def test_footer_links_and_jsonld_use_database_values(self):
        set_slot('phone', '+966 56 633 1262')
        html = self.client.get('/').content.decode()
        footer = html[html.index('<footer'):]
        self.assertIn('href="#faq"', footer)
        self.assertEqual(footer.count('<li><a href='), 3)
        self.assertNotIn('Near Batha Metro Station', footer)
        clinic = [b for b in jsonld_types(html) if 'MedicalClinic' in (b.get('@type') if isinstance(b.get('@type'), list) else [b.get('@type')])][0]
        self.assertEqual(clinic['telephone'], '+966566331262')
        self.assertIn('Batha', clinic['address']['streetAddress'])
        self.assertNotIn('geo', clinic)
        self.assertTrue(clinic['openingHoursSpecification'])
        c = ContactSettings.get_solo()
        c.latitude, c.longitude = Decimal('24.6'), Decimal('46.7')
        c.save()
        html = self.client.get('/').content.decode()
        clinic = [b for b in jsonld_types(html) if 'MedicalClinic' in (b.get('@type') if isinstance(b.get('@type'), list) else [b.get('@type')])][0]
        self.assertEqual(clinic['geo']['latitude'], '24.600000')

    def test_site_dict_contact_keys_removed(self):
        from .views import SITE
        for key in ('street', 'phone', 'phone_href', 'email', 'geo', 'gbp_url', 'map_embed_url', 'directions_url'):
            self.assertNotIn(key, SITE)


class ContactAdminTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client.force_login(get_user_model().objects.create_superuser('cadmin', 'c@example.com', 'x'))

    def test_pages_single_row_and_validation(self):
        r = self.client.get('/admin/landingpage/contactsettings/')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.client.get('/admin/landingpage/contactsettings/add/').status_code, 403)
        change = '/admin/landingpage/contactsettings/1/change/'
        html = self.client.get(change).content.decode()
        self.assertIn('Right here in Batha, Riyadh.', html)
        self.assertEqual(self.client.post('/admin/landingpage/contactsettings/1/delete/', {'post': 'yes'}).status_code, 403)
        base = {'area_en': 'Batha, Riyadh', 'area_ar': 'البطحاء', 'address_en': 'x', 'address_ar': 'س', 'maps_url': '', 'directions_url': '',
                'latitude': '24.6', 'longitude': '', 'email_to': ''}
        r = self.client.post(change, base)
        self.assertEqual(r.status_code, 200)
        self.assertIn('Fill in both the latitude and the longitude', r.content.decode())
        r = self.client.post(change, {**base, 'longitude': '46.7', 'maps_url': 'https://maps.app.goo.gl/x'})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(ContactSettings.get_solo().maps_url, 'https://maps.app.goo.gl/x')


# --- Floating contact buttons ---
from .contact import get_floating_contacts  # noqa: E402


class FloatingContactTests(TestCase):
    def setUp(self):
        cache.clear()
        InfoSlot.objects.filter(key__in=('phone', 'whatsapp')).delete()

    def floating(self, lang='en'):
        return get_floating_contacts(lang, UI[lang])

    def test_numbers_from_info_strip(self):
        set_slot('phone', '011 404 0188')
        set_slot('whatsapp', '+966 56 184 1555')
        f = self.floating()
        self.assertEqual(f['phone_href'], 'tel:+966114040188')
        self.assertTrue(f['wa_href'].startswith('https://wa.me/966561841555?text=Hello%2C%20I%20would%20like'))
        self.assertNotEqual(f['wa_href'], self.floating('ar')['wa_href'])
        self.assertFalse(f['chat'])

    def test_whatsapp_falls_back_to_phone(self):
        set_slot('phone', '+966 56 633 1262')
        self.assertTrue(self.floating()['wa_href'].startswith('https://wa.me/966566331262?'))

    def test_nothing_to_show(self):
        self.assertIsNone(self.floating())

    def test_chat_only_and_cache_invalidation(self):
        c = ContactSettings.get_solo()
        c.chat_agent_enabled = True
        c.save()
        self.assertEqual(self.floating(), {'phone_href': '', 'wa_href': '', 'chat': True})
        set_slot('phone', '011 404 0188')
        self.assertEqual(self.floating()['phone_href'], 'tel:+966114040188')

    def test_page_en_and_ar(self):
        set_slot('phone', '011 404 0188')
        for url in ('/', '/ar/'):
            html = self.client.get(url).content.decode()
            self.assertEqual(html.count('class="fc-stack"'), 1)
            self.assertIn('href="tel:+966114040188"', html)
            self.assertIn('css/floating.css', html)
            self.assertNotIn('data-chat-agent', html)
        self.assertIn('aria-label="Call the clinic"', self.client.get('/').content.decode())
        self.assertIn('aria-label="اتصل بالعيادة"', self.client.get('/ar/').content.decode())

    def test_no_stack_without_numbers(self):
        html = self.client.get('/').content.decode()
        self.assertNotIn('fc-stack', html)
        self.assertNotIn('floating.css', html)

    def test_chat_button_only_when_enabled(self):
        set_slot('phone', '011 404 0188')
        c = ContactSettings.get_solo()
        c.chat_agent_enabled = True
        c.save()
        html = self.client.get('/').content.decode()
        self.assertEqual(html.count('data-chat-agent'), 1)
        self.assertLess(html.index('fc-chat'), html.index('fc-wa'))

    def test_back_to_top_moved_to_opposite_corner(self):
        from django.contrib.staticfiles import finders
        css = open(finders.find('css/site.css'), encoding='utf-8').read()
        rule = css[css.index('.back-to-top {'):]
        rule = rule[:rule.index('}')]
        self.assertIn('inset-inline-start', rule)
        self.assertNotIn('inset-inline-end', rule)

    def test_admin_checkbox(self):
        self.client.force_login(get_user_model().objects.create_superuser('fadmin', 'f@example.com', 'x'))
        change = '/admin/landingpage/contactsettings/1/change/'
        self.assertIn('chat_agent_enabled', self.client.get(change).content.decode())
        c = ContactSettings.get_solo()
        r = self.client.post(change, {'area_en': c.area_en, 'area_ar': c.area_ar, 'address_en': c.address_en, 'address_ar': c.address_ar,
                                      'maps_url': '', 'directions_url': '', 'latitude': '', 'longitude': '', 'email_to': '', 'chat_agent_enabled': 'on'})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(ContactSettings.get_solo().chat_agent_enabled)


class InfoSlotPhoneLinkTests(TestCase):
    def setUp(self):
        cache.clear()

    def parts(self):
        return [s for s in get_info_slots('en', UI['en']) if s['key'] == 'phone'][0]['parts']

    def test_pasted_tel_prefix_is_not_shown(self):
        set_slot('phone', 'tel:+966566331262')
        p = self.parts()[0]
        self.assertEqual(p['text'], '+966566331262')
        self.assertEqual(p['href'], 'tel:+966566331262')

    def test_phone_link_overrides_first_number_only(self):
        set_slot('phone', '011 404 0188 · 056 998 6270')
        InfoSlot.objects.filter(key='phone').update(link_href='tel:+966566331262')
        cache.clear()
        p = self.parts()
        self.assertEqual(p[0]['href'], 'tel:+966566331262')
        self.assertEqual(p[1]['href'], 'tel:+966569986270')

    def test_phone_link_validation(self):
        slot = InfoSlot(key='phone', value='011 404 0188', link_href='tel:+966566331262')
        slot.full_clean()
        for bad in ('https://x.com', 'tel:0566331262', 'tel:+96'):
            with self.assertRaises(ValidationError, msg=bad):
                InfoSlot(key='phone', value='011 404 0188', link_href=bad).full_clean()
        with self.assertRaises(ValidationError):
            InfoSlot(key='email', value='a@b.com', link_href='tel:+966566331262').full_clean()


class InfoSlotEmailWhatsappLinkTests(TestCase):
    def setUp(self):
        cache.clear()
        InfoSlot.objects.filter(key__in=('phone', 'whatsapp', 'email')).delete()

    def part(self, key):
        return [s for s in get_info_slots('en', UI['en']) if s['key'] == key][0]['parts'][0]

    def test_email_link_override_and_default(self):
        set_slot('email', 'hello@example.com')
        self.assertEqual(self.part('email')['href'], 'mailto:hello@example.com')
        InfoSlot.objects.filter(key='email').update(link_href='mailto:hello@example.com?subject=Hi')
        cache.clear()
        self.assertEqual(self.part('email')['href'], 'mailto:hello@example.com?subject=Hi')

    def test_whatsapp_link_override_in_strip_contact_and_floating(self):
        set_slot('whatsapp', '+966 56 184 1555')
        self.assertEqual(self.part('whatsapp')['href'], 'https://wa.me/966561841555')
        InfoSlot.objects.filter(key='whatsapp').update(link_href='https://wa.me/966561841555?text=Hi')
        cache.clear()
        self.assertEqual(self.part('whatsapp')['href'], 'https://wa.me/966561841555?text=Hi')
        self.assertEqual(get_contact_section('en', UI['en'])['whatsapp']['href'], 'https://wa.me/966561841555?text=Hi')
        self.assertEqual(get_floating_contacts('en', UI['en'])['wa_href'], 'https://wa.me/966561841555?text=Hi')

    def test_validation(self):
        InfoSlot(key='email', value='a@b.com', link_href='mailto:a@b.com').full_clean()
        InfoSlot(key='whatsapp', value='+966 56 184 1555', link_href='https://wa.me/966561841555').full_clean()
        for key, value, bad in (('email', 'a@b.com', 'https://x.com'), ('email', 'a@b.com', 'mailto:nope'),
                                ('whatsapp', '+966 56 184 1555', 'https://example.com/966561841555'),
                                ('whatsapp', '+966 56 184 1555', 'wa.me/966561841555'), ('packages', '', 'https://x.com')):
            with self.assertRaises(ValidationError, msg=bad):
                InfoSlot(key=key, value=value, link_href=bad).full_clean()


class ContentExportImportTests(TestCase):
    def test_round_trip(self):
        import os
        import tempfile
        from django.core.management import call_command
        path = os.path.join(tempfile.mkdtemp(), 'content.json')
        before = (Doctor.objects.count(), DoctorScheduleSlot.objects.count(), InfoSlot.objects.count(), Department.objects.count())
        call_command('export_content', path, stdout=io.StringIO())
        Doctor.objects.all().delete()
        InfoSlot.objects.all().delete()
        call_command('import_content', path, yes=True, stdout=io.StringIO())
        after = (Doctor.objects.count(), DoctorScheduleSlot.objects.count(), InfoSlot.objects.count(), Department.objects.count())
        self.assertEqual(before, after)
        self.assertGreater(after[0], 0)


class SeedContentTests(TestCase):
    """The content stored for migration 0030 must be readable and its photos must be in the seed folder."""

    def test_seed_file_and_photos_are_consistent(self):
        import json
        from pathlib import Path
        seed = Path(__file__).resolve().parent / 'seed'
        records = json.loads((seed / 'landingpage_data.json').read_text(encoding='utf-8'))
        self.assertTrue(records)
        known = {m._meta.label_lower for m in apps.get_app_config('landingpage').get_models()}
        for rec in records:
            self.assertIn(rec['model'], known)
            for name in ('photo', 'logo', 'image', 'ad_image_en', 'ad_image_ar'):
                value = rec['fields'].get(name)
                if value:
                    self.assertTrue((seed / 'files' / value).exists(), value)
