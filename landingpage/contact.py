import logging
from urllib.parse import quote, quote_plus

from django.core.cache import cache
from django.db import DatabaseError

from .infostrip import arabic_digits, get_info_slots
from .models import ContactSettings, InfoSlot, ServiceEnquiryItem
from .packages import riyadh_today
from .serviceenquiry import default_whatsapp

logger = logging.getLogger(__name__)

CACHE_SECONDS = 3600
MISSING = object()


def cache_key(lang):
    return f'contact_raw:{lang}'


def format_intl(digits, lang):
    """966566331262 -> +966 56 633 1262 (other countries: + and the digits)."""
    digits = str(digits)
    text = f'+{digits[:3]} {digits[3:5]} {digits[5:8]} {digits[8:]}' if digits.startswith('966') and len(digits) == 12 else f'+{digits}'
    return arabic_digits(text) if lang == 'ar' else text


def _pick(lang, en, ar):
    return (lang == 'ar' and ar) or en


def _directions(s):
    if s.directions_url:
        return s.directions_url
    if s.latitude is not None and s.longitude is not None:
        return f'https://www.google.com/maps/dir/?api=1&destination={s.latitude},{s.longitude}'
    return None


def _embed(s):
    """Keyless Google Maps embed: the coordinates when set, otherwise a search for the address."""
    if s.latitude is not None and s.longitude is not None:
        q = f'{s.latitude},{s.longitude}'
    else:
        q = s.address_en or s.area_en
    return f'https://maps.google.com/maps?q={quote_plus(q)}&z=16&output=embed' if q else None


def _raw(lang, ui):
    s = ContactSettings.get_solo()
    slots = {slot['key']: slot['parts'] for slot in get_info_slots(lang, ui)}
    number = default_whatsapp()
    wa_link = (InfoSlot.objects.filter(key=InfoSlot.WHATSAPP, is_enabled=True).values_list('link_href', flat=True).first() or '').strip()
    mail = (s.email_to or '').strip()
    if not mail:
        email_parts = slots.get(InfoSlot.EMAIL) or []
        mail = email_parts[0]['text'] if email_parts else ''
    services = [{'id': item.pk, 'name': _pick(lang, item.name_en, item.name_ar), 'number': item.effective_whatsapp_number(number) or ''}
                for item in ServiceEnquiryItem.objects.filter(is_active=True)]
    return {
        'area': _pick(lang, s.area_en, s.area_ar),
        'address': _pick(lang, s.address_en, s.address_ar),
        'address_en': s.address_en,
        'maps_url': s.maps_url or None,
        'embed_url': _embed(s),
        'directions_url': _directions(s),
        'phone': slots.get(InfoSlot.PHONE) or [],
        'email': slots.get(InfoSlot.EMAIL) or [],
        'hours': slots.get(InfoSlot.HOURS) or [],
        'whatsapp': {'text': format_intl(number, lang), 'href': wa_link or f'https://wa.me/{number}'} if number else None,
        'wa_link': wa_link,
        'wa_default': number or '',
        'mail_to': mail,
        'services': services,
        'chat_enabled': s.chat_agent_enabled,
        'geo': {'lat': str(s.latitude), 'lng': str(s.longitude)} if s.latitude is not None and s.longitude is not None else None,
    }


def get_contact_section(lang, ui):
    """Everything the Contact section shows. Never None: on a database error a minimal version is returned."""
    key = cache_key(lang)
    data = cache.get(key, MISSING)
    if data is MISSING:
        try:
            data = _raw(lang, ui)
        except DatabaseError:
            logger.exception('Could not load the contact section')
            return {'area': '', 'address': '', 'address_en': '', 'geo': None, 'maps_url': None, 'embed_url': None, 'directions_url': None, 'phone': [], 'email': [], 'hours': [], 'chat_enabled': False, 'wa_link': '',
                    'whatsapp': None, 'wa_default': '', 'mail_to': '', 'services': [], 'heading': ui['ct_find_heading_plain'],
                    'has_form': False, 'today': riyadh_today().isoformat()}
        cache.set(key, data, CACHE_SECONDS)
    area = data['area']
    return {**data,
            'heading': ui['ct_find_heading'].format(area=area) if area else ui['ct_find_heading_plain'],
            'has_form': bool(data['wa_default'] or data['mail_to']),
            'today': riyadh_today().isoformat()}   # the earliest date the form offers; never cached


def get_floating_contacts(lang, ui):
    """Call / WhatsApp / chat buttons that float on every page; numbers come from the Info strip."""
    data = get_contact_section(lang, ui)
    phone = (data['phone'] or [{}])[0].get('href') or ''
    number = data['wa_default'] or ''
    wa_href = data['wa_link'] or (f"https://wa.me/{number}?text={quote(ui['fc_wa_text'], safe='')}" if number else '')
    if not (phone or wa_href or data['chat_enabled']):
        return None
    return {'phone_href': phone, 'wa_href': wa_href, 'chat': data['chat_enabled']}


def nap(lang, ui):
    """Address, phone and map data for the footer and the structured data (empty values when not set)."""
    data = get_contact_section(lang, ui)
    phone = (data['phone'] or [{}])[0]
    return {
        'phone_display': phone.get('text') or '',
        'phone_href': (phone.get('href') or '').removeprefix('tel:'),
        'address': data['address'],
        'address_en': data['address_en'],
        'hours': data['hours'],
        'maps_url': data['maps_url'],
        'geo': data['geo'],
    }
