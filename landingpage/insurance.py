import logging
import math

from django.core.cache import cache
from django.db import DatabaseError

from .infostrip import tel_href
from .models import InsuranceProvider, InsuranceSettings
from .serviceenquiry import build_wa_link, default_phone, default_whatsapp

logger = logging.getLogger(__name__)

CACHE_SECONDS = 3600
MISSING = object()
ANIMATE_FROM = 5          # this many providers or more: the strip moves; fewer are shown still
SECONDS_PER_CARD = 3.1    # per column: (tile width + gap) / speed = (150 + 14) px / 35 px/s; keep in step with insurance.css
TILE_PX = 164             # tile width + gap
MAX_STRIP_PX = 1240       # widest strip (full card width on tablets)


# TODO: point this at the insurance providers page once it exists (kept as a real link for SEO).
VIEW_ALL_URL = '#insurance'


def cache_key(lang):
    return f'insurance_section:{lang}'


def _build(lang, ui):
    ar = lang == 'ar'
    providers = []
    for p in InsuranceProvider.objects.filter(is_active=True):
        name = (ar and p.name_ar) or p.name_en
        alt = (ar and p.logo_alt_ar) or (not ar and p.logo_alt_en) or ui['insurance_logo_alt'].format(name=name)
        providers.append({'name': name, 'logo': p.logo_urls(), 'alt': alt})

    settings = InsuranceSettings.get_solo()
    whatsapp = settings.whatsapp or default_whatsapp()
    phone_href = tel_href(settings.phone) if settings.phone else None
    if not phone_href:
        number = default_phone()
        phone_href = f'tel:+{number}' if number else None

    count = len(providers)
    animate = count >= ANIMATE_FROM
    # The animated strip has two rows filled column by column. An odd list would leave a hole at every set
    # boundary, so then the repeating unit is two sets (count columns); the total number of sets is kept even.
    odd = count % 2 == 1
    columns = count if odd else count // 2
    if animate:
        # enough columns to cover the widest strip plus the distance the track travels (one period)
        sets = math.ceil((MAX_STRIP_PX + columns * TILE_PX) / (count / 2 * TILE_PX))
        copies = min(12, sets + sets % 2) if odd else min(12, sets)
    else:
        copies = 1
    return {
        'eyebrow': ui['insurance_eyebrow'],
        'heading': ui['insurance_heading'],
        'body': ui['insurance_body'],
        'strip_label': ui['insurance_strip_label'],
        'whatsapp_label': ui['insurance_whatsapp_btn'],
        'call_label': ui['insurance_call_btn'],
        'wa_href': build_wa_link(whatsapp, ui['insurance_wa_message']) if whatsapp else None,
        'tel_href': phone_href,
        'view_all_label': ui['insurance_view_all'],
        'view_all_url': VIEW_ALL_URL,
        'providers': providers,
        'count': count,
        'columns': columns,
        'animate': animate,
        'copies': copies,
        'copies_range': list(range(copies - 1)),  # how many duplicate sets follow the real one
        'duration': round(columns * SECONDS_PER_CARD, 1),
    }


def get_insurance_section(lang, ui):
    """Section text, providers and ready-made links for `lang`, or None when the data cannot be loaded.

    Cached per language; cleared when a provider, the insurance settings or an info strip slot changes.
    """
    key = cache_key(lang)
    section = cache.get(key, MISSING)
    if section is MISSING:
        try:
            section = _build(lang, ui)
        except DatabaseError:
            logger.exception('Could not load the insurance section')
            return None
        cache.set(key, section, CACHE_SECONDS)
    return section
