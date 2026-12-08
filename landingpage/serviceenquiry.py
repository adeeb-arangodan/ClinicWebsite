import logging
from urllib.parse import quote

from django.core.cache import cache
from django.db import DatabaseError
from django.utils.text import slugify

from .infostrip import PHONE_SPLIT, tel_href
from .models import InfoSlot, ServiceEnquiryItem

logger = logging.getLogger(__name__)

CACHE_SECONDS = 3600
MISSING = object()


def cache_key(lang):
    return f'service_section:{lang}'


def build_wa_link(number, message):
    """A wa.me link with `message` pre-filled (URL-encoded)."""
    return f'https://wa.me/{number}?text={quote(message, safe="")}'


def _slot_number(keys):
    """The first usable number held by the Info strip slots `keys`, tried in that order, as tel digits ('' if none)."""
    values = dict(InfoSlot.objects.filter(key__in=keys).values_list('key', 'value'))
    for key in keys:
        for part in PHONE_SPLIT.split(values.get(key, '')):
            href = tel_href(part)
            if href:
                return href[len('tel:+'):]
    return ''


def default_whatsapp():
    """The clinic's WhatsApp number: the Info strip WhatsApp slot, else the first Phone slot number.

    Returned as digits with country code ('' if neither holds a usable number).
    """
    return _slot_number((InfoSlot.WHATSAPP, InfoSlot.PHONE))


def default_phone():
    """The clinic's phone number: the first Info strip Phone slot number, as digits with country code ('' if none)."""
    return _slot_number((InfoSlot.PHONE,))


def _build(lang, ui):
    default = default_whatsapp()
    ar = lang == 'ar'
    items = []
    for item in ServiceEnquiryItem.objects.filter(is_active=True):
        number = item.effective_whatsapp_number(default)
        if not number:
            continue
        label = (ar and item.name_ar) or item.name_en
        template = (item.message_ar if ar else item.message_en) or ui['wa_message']
        message = template.replace('{service}', label)
        items.append({
            'label': label,
            'href': build_wa_link(number, message),
            'slug': slugify(item.name_en),
        })
    if not items:
        return None

    return {'heading': ui['service_heading'], 'subtitle': ui['service_subtitle'],
            'badge': ui['service_badge'], 'items': items}


def get_service_section(lang, ui):
    """Section text and ready-made WhatsApp links for `lang`, or None when nothing can be shown.

    Cached per language; the cache is cleared when an item or an info strip slot changes.
    A database error is logged and the section is simply left out.
    """
    key = cache_key(lang)
    section = cache.get(key, MISSING)
    if section is MISSING:
        try:
            section = _build(lang, ui)
        except DatabaseError:
            logger.exception('Could not load the service enquiry section')
            return None
        cache.set(key, section, CACHE_SECONDS)
    return section
