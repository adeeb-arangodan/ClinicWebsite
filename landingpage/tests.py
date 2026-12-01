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
