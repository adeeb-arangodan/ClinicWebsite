import logging
import re

from django.core.cache import cache
from django.db import DatabaseError

from .models import FaqItem

logger = logging.getLogger(__name__)

CACHE_SECONDS = 3600
MISSING = object()


def cache_key(lang):
    return f'faq_raw:{lang}'


def paragraphs(text):
    """Blank lines split paragraphs; single newlines are kept (shown as line breaks)."""
    parts = re.split(r'\n\s*\n', (text or '').replace('\r\n', '\n').strip())
    return [re.sub(r'[ \t]+', ' ', p).strip() for p in parts if p.strip()]


def _raw(lang):
    ar = lang == 'ar'
    rows = []
    for it in FaqItem.objects.filter(is_active=True):
        q, a = (it.question_ar, it.answer_ar) if ar else (it.question_en, it.answer_en)
        if not q or not a:   # Arabic page: never fall back to English text
            continue
        paras = paragraphs(a)
        rows.append({'id': it.pk, 'question': q, 'paragraphs': paras, 'plain': ' '.join(p.replace('\n', ' ') for p in paras)})
    return rows


def get_faq_section(lang, ui):
    """Section text and items for `lang`, or None when there is nothing to show."""
    key = cache_key(lang)
    rows = cache.get(key, MISSING)
    if rows is MISSING:
        try:
            rows = _raw(lang)
        except DatabaseError:
            logger.exception('Could not load the FAQ section')
            return None
        cache.set(key, rows, CACHE_SECONDS)
    if not rows:
        return None
    return {'eyebrow': ui['fq_eyebrow'], 'heading': ui['fq_heading'], 'subtitle': ui['fq_subtitle'],
            'items': rows, 'count': len(rows)}


def faq_jsonld(section):
    """schema.org FAQPage for the visible items, or None."""
    if not section:
        return None
    return {
        '@context': 'https://schema.org',
        '@type': 'FAQPage',
        'mainEntity': [{'@type': 'Question', 'name': it['question'], 'acceptedAnswer': {'@type': 'Answer', 'text': it['plain']}}
                       for it in section['items']],
    }
