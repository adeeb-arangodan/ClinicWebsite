import logging
from pathlib import Path

from django.conf import settings
from django.core.cache import cache
from django.db import DatabaseError

from .models import ClinicPhoto

logger = logging.getLogger(__name__)

CACHE_SECONDS = 3600
MISSING = object()
SLIDER_FROM = 4   # more photos than this minus one (i.e. four or more) use the slider


def cache_key(lang):
    return f'gallery_raw:{lang}'


def _files_exist(urls):
    media = settings.MEDIA_URL
    return all(Path(settings.MEDIA_ROOT, u[len(media):]).exists() for u in urls.values())


def _raw(lang):
    """Plain data of the active photos, in display order (cached; nothing here depends on the date)."""
    ar = lang == 'ar'
    rows = []
    for p in ClinicPhoto.objects.filter(is_active=True).select_related('tag'):
        urls = p.image_urls()
        if not urls or not _files_exist(urls):
            logger.warning('Gallery photo %s has no image files; skipped', p.pk)
            continue
        tag = (ar and p.tag.name_ar) or p.tag.name_en
        rows.append({
            'id': p.pk, 'tag': tag, 'featured': p.featured, 'urls': urls,
            'title': (ar and p.title_ar) or p.title_en,
            'alt': (ar and p.alt_ar) or p.alt_en or tag,
        })
    rows.sort(key=lambda r: not r['featured'])   # stable: featured first, otherwise admin order
    return rows


def get_gallery_section(lang, ui):
    """Section text and photos for `lang`, or None when there is nothing to show."""
    key = cache_key(lang)
    rows = cache.get(key, MISSING)
    if rows is MISSING:
        try:
            rows = _raw(lang)
        except DatabaseError:
            logger.exception('Could not load the clinic gallery')
            return None
        cache.set(key, rows, CACHE_SECONDS)
    if not rows:
        return None
    return {
        'eyebrow': ui['gl_eyebrow'],
        'heading': ui['gl_heading'],
        'subtitle': ui['gl_subtitle'],
        'photos': rows,
        'count': len(rows),
        'slider': len(rows) >= SLIDER_FROM,
        'position_template': ui['gl_position'],
    }
