import logging
from urllib.parse import quote

from django.core.cache import cache
from django.db import DatabaseError
from django.utils.text import slugify

from .models import ClinicContact, ServiceEnquiryItem

logger = logging.getLogger(__name__)

CACHE_SECONDS = 3600
MISSING = object()


def cache_key(lang):
    return f'service_section:{lang}'


def _build(lang, ui):
    contact = ClinicContact.get_solo()
    ar = lang == 'ar'
    items = []
    for item in ServiceEnquiryItem.objects.filter(is_active=True):
        number = item.effective_whatsapp_number(contact.whatsapp_number)
        if not number:
            continue
        label = (ar and item.name_ar) or item.name_en
        template = (item.message_ar if ar else item.message_en) or ui['wa_message']
        message = template.replace('{service}', label)
        items.append({
            'label': label,
            'href': f'https://wa.me/{number}?text={quote(message, safe="")}',
            'slug': slugify(item.name_en),
        })
    if not items:
        return None

    def text(field):
        return (getattr(contact, f'service_{field}_{lang}') or ui[f'service_{field}'])

    return {'heading': text('heading'), 'subtitle': text('subtitle'), 'badge': text('badge'), 'items': items}


def get_service_section(lang, ui):
    """Section text and ready-made WhatsApp links for `lang`, or None when nothing can be shown.

    Cached per language; the cache is cleared when an item or the clinic contact changes.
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
