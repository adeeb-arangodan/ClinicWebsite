import logging
from collections import namedtuple
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from django.core.cache import cache
from django.db import DatabaseError
from django.utils.html import format_html

from .infostrip import ARABIC_DIGITS
from .models import HealthPackage
from .serviceenquiry import build_wa_link, default_whatsapp

logger = logging.getLogger(__name__)

CACHE_SECONDS = 3600
MISSING = object()
SCROLL_FROM = 6   # this many tests or more: the list box on the card scrolls (keep in step with packages.css)

# Shows "More details" on every card, linking to /packages/#<slug>. TODO: that page does not exist yet; set to False to hide the button until it does.
PACKAGES_PAGE_ENABLED = True

RIYADH = timezone(timedelta(hours=3))  # Saudi Arabia has no daylight saving time
EN_MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
AR_MONTHS = ['يناير', 'فبراير', 'مارس', 'أبريل', 'مايو', 'يونيو', 'يوليو', 'أغسطس', 'سبتمبر', 'أكتوبر', 'نوفمبر', 'ديسمبر']

Price = namedtuple('Price', 'state actual offer pct ends')


def resolve_price(actual, offer, valid_from, valid_until, today):
    """What to show for a package on `today`: state 'none', 'actual' or 'offer' (an offer is valid only
    inside its dates and only when it is lower than the regular price)."""
    if actual is None:
        return Price('none', None, None, None, None)
    if offer is None:
        return Price('actual', actual, None, None, None)
    started = valid_from is None or today >= valid_from
    not_ended = valid_until is None or today <= valid_until
    if started and not_ended and offer < actual:
        pct = int((actual - offer) * 100 // actual)
        return Price('offer', actual, offer, pct, valid_until)
    return Price('actual', actual, None, None, None)


def riyadh_today():
    return datetime.now(RIYADH).date()


def cache_key(lang):
    return f'packages_raw:{lang}'


def _digits(text, lang):
    return str(text).translate(ARABIC_DIGITS) if lang == 'ar' else str(text)


def _amount(value, lang):
    text = f'{value:,.0f}' if value == value.to_integral_value() else f'{value:,.2f}'
    if lang == 'ar':
        text = _digits(text, lang).replace(',', '٬').replace('.', '٫')
    return text


def _money(value, lang, ui):
    return ui['pk_currency_fmt'].format(amount=_amount(value, lang))


def _money_html(value, lang, ui):
    """Like _money, with the number in its own left-to-right run so digits never reorder inside Arabic text."""
    return format_html(ui['pk_currency_fmt'], amount=format_html('<bdi dir="ltr">{}</bdi>', _amount(value, lang)))


def _date(value, lang):
    if lang == 'ar':
        return _digits(f'{value.day} ', lang) + f'{AR_MONTHS[value.month - 1]} ' + _digits(value.year, lang)
    return f'{value.day} {EN_MONTHS[value.month - 1]} {value.year}'


def _raw(lang):
    """The language-specific package data that does not depend on the date (this is what is cached)."""
    ar = lang == 'ar'
    default = default_whatsapp()
    rows = []
    for p in HealthPackage.objects.filter(is_active=True).prefetch_related('tests'):
        flyer, flyer_lang = p.ad_urls(lang), lang
        if not flyer:
            flyer_lang = 'en' if ar else 'ar'
            flyer = p.ad_urls(flyer_lang)
        title = (ar and p.title_ar) or p.title_en
        alt = (getattr(p, f'ad_image_alt_{flyer_lang}') if flyer else '') or title
        rows.append({
            'slug': p.slug,
            'title': title,
            'subtitle': (ar and p.subtitle_ar) or p.subtitle_en,
            'badge': (ar and p.badge_ar) or p.badge_en,
            'actual': p.actual_price, 'offer': p.offer_price,
            'valid_from': p.offer_valid_from, 'valid_until': p.offer_valid_until,
            'flyer': flyer, 'flyer_alt': alt,
            'number': p.whatsapp_number or default,
            'tests': [(ar and t.name_ar) or t.name_en for t in p.tests.all()],
        })
    return rows


def _card(row, index, lang, ui, today):
    price = resolve_price(row['actual'], row['offer'], row['valid_from'], row['valid_until'], today)
    title = row['title']
    show = {'state': price.state}
    if price.state in ('actual', 'offer'):
        show['actual'] = _money_html(price.actual, lang, ui)
    if price.state == 'offer':
        show['offer'] = _money_html(price.offer, lang, ui)
        show['pct'] = _digits(price.pct, lang)
        show['save'] = ui['pk_save'].format(pct=show['pct']) if price.pct >= 1 else ''
        show['ends'] = ui['pk_offer_ends'].format(date=_date(price.ends, lang)) if price.ends else ''
        message = ui['pk_wa_message_priced'].format(package=title, offer_price=_money(price.offer, lang, ui),
                                                     actual_price=_money(price.actual, lang, ui))
    else:
        message = ui['pk_wa_message'].format(package=title)
    tests = row['tests']
    flyer = row['flyer']
    prefix = '/ar' if lang == 'ar' else ''
    return {
        'slug': row['slug'],
        'num': _digits(f'{index:02d}', lang),
        'title': title,
        'subtitle': row['subtitle'],
        'badge': row['badge'],
        'tests': tests,
        'scrolls': len(tests) >= SCROLL_FROM,
        'price': show,
        'flyer': flyer,
        'flyer_alt': row['flyer_alt'],
        'wa_href': build_wa_link(row['number'], message) if row['number'] else None,
        'navigate_url': f'{prefix}/packages/#{row["slug"]}' if PACKAGES_PAGE_ENABLED else None,
        'view_aria': ui['pk_view_aria'].format(title=title),
        'navigate_aria': ui['pk_navigate_aria'].format(title=title),
        'enquire_aria': ui['pk_enquire_aria'].format(title=title),
    }


def get_packages_section(lang, ui, today=None):
    """Section text and cards for `lang`, or None when there is nothing to show.

    The date-independent data is cached per language; prices, offers and links are worked out on every
    render, so an offer that has ended never comes from the cache.
    """
    key = cache_key(lang)
    rows = cache.get(key, MISSING)
    if rows is MISSING:
        try:
            rows = _raw(lang)
        except DatabaseError:
            logger.exception('Could not load the packages section')
            return None
        cache.set(key, rows, CACHE_SECONDS)
    if not rows:
        return None
    today = today or riyadh_today()
    cards = [_card(r, i, lang, ui, today) for i, r in enumerate(rows, 1)]
    return {
        'eyebrow': ui['pk_eyebrow'],
        'heading': ui['pk_heading'],
        'subtitle': ui['pk_subtitle'],
        'cards': cards,
        'count': len(cards),
        'position_template': ui['pk_position'],
    }
