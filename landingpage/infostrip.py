import logging
import re

from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.db import DatabaseError

from .models import InfoSlot
from .whatsapp import normalize_whatsapp

logger = logging.getLogger(__name__)

CACHE_SECONDS = 3600
ICONS = {'packages': 'star', 'hours': 'clock', 'location': 'pin', 'phone': 'phone', 'whatsapp': 'chat', 'email': 'mail'}
ARABIC_DIGITS = str.maketrans('0123456789', '٠١٢٣٤٥٦٧٨٩')
PHONE_SPLIT = re.compile(r'[·|,/]')


def cache_key(lang):
    return f'info_strip:{lang}'


def arabic_digits(text):
    return str(text).translate(ARABIC_DIGITS)


def tel_href(text):
    """Return a tel: href for a phone number typed as text, or None if it does not look like one."""
    digits = re.sub(r'[^\d+]', '', text)
    if digits.startswith('+'):
        number = digits
    elif digits.startswith('00'):
        number = '+' + digits[2:]
    elif digits.startswith('966'):
        number = '+' + digits
    elif digits.startswith('0'):
        number = '+966' + digits[1:]
    else:
        return None
    if not 9 <= len(number) - 1 <= 15 or not number[1:].isdigit():
        return None
    return f'tel:{number}'


def _localised(text, lang):
    return arabic_digits(text) if lang == 'ar' else text


def _parts(slot, lang, ui):
    """The visible value of a slot as a list of {text, href, ltr} parts."""
    if slot.key == InfoSlot.PACKAGES:
        return [{'text': ui['view_packages'], 'href': '#packages', 'ltr': False}]
    value = (lang == 'ar' and slot.value_ar) or slot.value
    if slot.key == InfoSlot.PHONE:
        parts = []
        for piece in PHONE_SPLIT.split(value):
            piece = re.sub(r'^\s*tel:', '', piece, flags=re.I).strip()   # a pasted tel: prefix is not part of the visible number
            if piece:
                parts.append({'text': _localised(piece, lang), 'href': tel_href(piece), 'ltr': True})
        if parts and slot.link_href:
            parts[0]['href'] = slot.link_href.strip()
        return parts
    if slot.key == InfoSlot.WHATSAPP:
        try:
            href = f'https://wa.me/{normalize_whatsapp(value)}'
        except ValidationError:
            href = None
        return [{'text': _localised(value.strip(), lang), 'href': slot.link_href.strip() or href, 'ltr': True}]
    if slot.key == InfoSlot.EMAIL:
        return [{'text': value.strip(), 'href': slot.link_href.strip() or f'mailto:{value.strip()}', 'ltr': True}]
    return [{'text': _localised(value.strip(), lang), 'href': slot.link_href or None, 'ltr': False}]


def get_info_slots(lang, ui):
    """Enabled info-strip slots for `lang`: one query on a cold cache, none on a warm one.

    A database error is logged and returns an empty list, so the page still renders without the strip.
    """
    key = cache_key(lang)
    slots = cache.get(key)
    if slots is not None:
        return slots
    try:
        rows = list(InfoSlot.objects.filter(is_enabled=True).order_by('order', 'id'))
    except DatabaseError:
        logger.exception('Could not load info strip slots')
        return []
    slots = []
    for row in rows:
        parts = _parts(row, lang, ui)
        if not parts:
            continue
        slots.append({
            'key': row.key,
            'icon': ICONS[row.key],
            'heading': ui['strip_headings'][row.key],
            'parts': parts,
        })
    cache.set(key, slots, CACHE_SECONDS)
    return slots
