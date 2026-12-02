import re
from unittest import mock

from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.db import DatabaseError
from django.test import TestCase

from .infostrip import arabic_digits, get_info_slots, tel_href
from .models import InfoSlot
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
