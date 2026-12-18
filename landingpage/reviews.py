import logging
from decimal import ROUND_HALF_UP, Decimal

from django.core.cache import cache
from django.db import DatabaseError

from .models import GoogleReview, ReviewsSummary
from .packages import _date, _digits

logger = logging.getLogger(__name__)

CACHE_SECONDS = 3600
MISSING = object()
SLIDER_FROM = 4   # four or more reviews use the slider


def cache_key(lang):
    return f'reviews_raw:{lang}'


def format_rating(value, lang):
    text = f'{Decimal(value):.1f}'
    return _digits(text, lang).replace('.', '٫') if lang == 'ar' else text


def format_count(n, lang):
    """742, 1.8k, 2k, 12.3k (Arabic: Arabic digits and the word for thousand)."""
    if n < 1000:
        return _digits(n, lang)
    k = min(Decimal(n) / 1000, Decimal('999.9')).quantize(Decimal('0.1'), rounding=ROUND_HALF_UP)
    text = f'{k:f}'.removesuffix('.0')
    if lang == 'ar':
        return _digits(text, lang).replace('.', '٫') + ' ألف'
    return text + 'k'


def star_fill_percent(value):
    return float(Decimal(value) * 20)


def _summary(lang, ui):
    s = ReviewsSummary.objects.filter(pk=1).first()
    if not s:
        return None, None
    links = {'google': s.google_reviews_url or None, 'write': s.write_review_url or None}
    if s.rating is None or s.review_count is None:
        return None, links
    rating, count = format_rating(s.rating, lang), format_count(s.review_count, lang)
    template = ui['rv_summary_one'] if s.review_count == 1 else ui['rv_summary']
    return {
        'rating': rating, 'count': count, 'count_exact': _digits(f'{s.review_count:,}', lang),
        'fill': star_fill_percent(s.rating), 'rating_exact': f'{Decimal(s.rating):.1f}',
        'text': template.format(rating=rating, count=count),
        'rest': template.format(rating='\0', count=count).replace('\0', '', 1).strip(),
    }, links


def _raw(lang, ui):
    reviews = [{
        'id': r.pk, 'name': r.author_name, 'text': r.text, 'iso': r.review_date.isoformat(),
        'date': _date(r.review_date, lang), 'fill': r.rating * 20,
        'rating_label': ui['rv_stars_label'].format(n=_digits(r.rating, lang)),
    } for r in GoogleReview.objects.filter(is_active=True)]
    summary, links = _summary(lang, ui)
    return {'reviews': reviews, 'summary': summary, 'links': links or {'google': None, 'write': None}}


def get_reviews_section(lang, ui):
    """Section text, reviews, overall rating and links for `lang`, or None when there is no active review."""
    key = cache_key(lang)
    data = cache.get(key, MISSING)
    if data is MISSING:
        try:
            data = _raw(lang, ui)
        except DatabaseError:
            logger.exception('Could not load the reviews section')
            return None
        cache.set(key, data, CACHE_SECONDS)
    if not data['reviews']:
        return None
    return {
        'eyebrow': ui['rv_eyebrow'],
        'heading': ui['rv_heading'],
        'reviews': data['reviews'],
        'count': len(data['reviews']),
        'slider': len(data['reviews']) >= SLIDER_FROM,
        'position_template': ui['rv_position'],
        'summary': data['summary'],
        'links': data['links'],
    }
