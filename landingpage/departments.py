import logging

from django.core.cache import cache
from django.db import DatabaseError

from .models import DEPARTMENT_ACCENT_ORDER, Department
from .serviceenquiry import default_whatsapp

logger = logging.getLogger(__name__)

CACHE_SECONDS = 3600
MISSING = object()

# Every card links to the department page /departments/<slug>/ (AR: /ar/departments/<slug>/).
# TODO: that page is not built yet, so the link leads to a 404. Set to False to hide "More details" until it exists.
DEPARTMENT_PAGES_ENABLED = True


def cache_key(lang):
    return f'departments_raw:{lang}'


def _raw(lang):
    """Plain data of the departments shown as cards, in order (cached; nothing here depends on the date)."""
    ar = lang == 'ar'
    rows = []
    for d in Department.objects.filter(show_in_services=True):
        name = (ar and d.name_ar) or d.name_en
        text = (ar and d.main_description_ar) or d.main_description_en
        if not name or not text:
            continue
        urls = d.image_urls()
        rows.append({
            'slug': d.slug, 'name': name, 'text': text, 'icon': d.icon, 'accent': d.accent,
            'number': d.whatsapp_number,
            # Prepared for the future department page; none of this is shown on the home page.
            'sub_paragraphs': d.sub_paragraphs(lang),
            'image': ({**urls, 'alt': (ar and d.image_alt_ar) or d.image_alt_en or name} if urls else None),
        })
    return rows


def _card(row, index, lang, ui, default):
    prefix = '/ar' if lang == 'ar' else ''
    return {
        'slug': row['slug'],
        'name': row['name'],
        'text': row['text'],
        'icon': row['icon'] or 'heart',
        'accent': row['accent'] or DEPARTMENT_ACCENT_ORDER[index % len(DEPARTMENT_ACCENT_ORDER)],
        'url': f'{prefix}/departments/{row["slug"]}/' if DEPARTMENT_PAGES_ENABLED else None,
        'more_aria': ui['dp_more_aria'].format(name=row['name']),
        'whatsapp': row['number'] or default or None,   # for the department page; not shown on the card
        'image': row['image'],
        'sub_paragraphs': row['sub_paragraphs'],
    }


def get_departments_section(lang, ui):
    """Section text and cards for `lang`, or None when there is nothing to show."""
    key = cache_key(lang)
    rows = cache.get(key, MISSING)
    if rows is MISSING:
        try:
            rows = _raw(lang)
        except DatabaseError:
            logger.exception('Could not load the departments section')
            return None
        cache.set(key, rows, CACHE_SECONDS)
    if not rows:
        return None
    try:
        default = default_whatsapp()
    except DatabaseError:
        default = None
    cards = [_card(r, i, lang, ui, default) for i, r in enumerate(rows)]
    return {
        'eyebrow': ui['dp_eyebrow'],
        'heading': ui['dp_heading'],
        'subtitle': ui['dp_subtitle'],
        'cards': cards,
        'count': len(cards),
        'position_template': ui['dp_position'],
    }
