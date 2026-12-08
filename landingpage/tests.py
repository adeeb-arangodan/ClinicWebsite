import re
from datetime import date, datetime, time, timezone
from unittest import mock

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
        'location': {'value': 'Makkah'},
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
        http_link = InfoSlot(key='location', value='Makkah', link_href='http://maps.example.com')
        with self.assertRaises(ValidationError):
            http_link.clean()
        InfoSlot(key='location', value='Makkah', link_href='https://maps.example.com').clean()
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
        DoctorsSettings.objects.update(detail_pages_enabled=True)
        cache.clear()
        card = self.cards()['mohammed-kamal']
        self.assertEqual((card['details_href'], card['details_external']), ('/doctors/mohammed-kamal/', False))
        self.assertEqual(self.cards(lang='ar')['mohammed-kamal']['details_href'], '/ar/doctors/mohammed-kamal/')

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
        slot = DoctorScheduleSlot.objects.filter(
            doctor__slug='mohammed-kamal', weekday=schedule_date(datetime.now(timezone.utc), time(0)).weekday(), sort_order=1,
            slot_type='working').first()
        slot.end_time = time(12)
        slot.save()
        self.assertIn('9 AM – 12 PM', self.client.get('/').content.decode().replace('\xa0', ' '))
        DoctorsSettings.objects.update_or_create(pk=1, defaults={'heading_en': 'Our specialists'})
        self.assertIn('Our specialists', self.client.get('/').content.decode())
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
        self.assertIn('<bdi dir="ltr">9 AM', html)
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
            self.assertEqual(im.size, (120, 120))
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
        for i in range(25):
            InsuranceProvider.objects.create(name_en=f'P{i}', name_ar=f'ش{i}')
        response = self.client.get(reverse('admin:landingpage_insuranceprovider_changelist'))
        self.assertContains(response, '25 insurance providers are active')
