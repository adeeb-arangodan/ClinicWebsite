"""Builder for the Our Doctors section.

The cache holds raw data per language (doctors, schedule rules, periods, overrides, settings, default number).
Today's schedule is resolved at render time, so a cached value can never show yesterday's schedule.
"""
import logging
from datetime import datetime, time, timedelta, timezone

from django.core.cache import cache
from django.db import DatabaseError
from django.db.models import Prefetch, Q

from . import schedule
from .models import Doctor, DoctorScheduleSlot, DoctorsSettings, ScheduleOverride
from .serviceenquiry import build_wa_link, default_whatsapp

logger = logging.getLogger(__name__)

CACHE_SECONDS = 3600
MISSING = object()
TEXT_FIELDS = ('eyebrow', 'heading', 'subtitle', 'schedule_label', 'disclaimer',
               'on_duty_label', 'enquire_label', 'details_label')
EXPIRED_DAYS_KEPT = 2


def cache_key(lang):
    return f'doctors_raw:{lang}'


def _slots(rows):
    return tuple(schedule.Slot(r.start_time, r.end_time) for r in rows)


def _rules(slot_rows, ar):
    """DayRule list per doctor id from the slot rows, plus the periods those rows belong to."""
    groups = {}
    periods = {}
    for row in slot_rows:
        if row.period_id:
            periods[row.period_id] = schedule.Period(row.period_id, row.period.date_from, row.period.date_to)
        groups.setdefault((row.doctor_id, row.period_id, row.weekday), []).append(row)
    rules = {}
    for (doctor_id, period_id, weekday), rows in groups.items():
        off = [r for r in rows if r.slot_type == DoctorScheduleSlot.OFF]
        if off:
            note = (ar and off[0].note_ar) or off[0].note_en
            rule = schedule.DayRule(period_id, weekday, True, (), note)
        else:
            rows.sort(key=lambda r: (r.sort_order, r.start_time))
            rule = schedule.DayRule(period_id, weekday, False, _slots(rows))
        rules.setdefault(doctor_id, []).append(rule)
    return rules, list(periods.values())


def _overrides(ar, cutoff):
    rows = (ScheduleOverride.objects.filter(is_active=True, date_to__gte=cutoff)
            .prefetch_related(Prefetch('doctors', queryset=Doctor.objects.only('id')), 'slots'))
    return [schedule.Override(
        id=o.id, date_from=o.date_from, date_to=o.date_to, all_doctors=o.applies_to_all_doctors,
        doctor_ids=frozenset(d.id for d in o.doctors.all()), off=o.mode == ScheduleOverride.OFF,
        slots=_slots(sorted(o.slots.all(), key=lambda s: (s.sort_order, s.start_time))),
        note=(ar and o.note_ar) or o.note_en, updated=o.updated_at) for o in rows]


def _doctor(d, ar):
    dept = d.department
    return {
        'id': d.id,
        'slug': d.slug,
        'name': (ar and d.name_ar) or d.name_en,
        'dept_slug': dept.slug,
        'dept_label': (ar and dept.name_ar) or dept.name_en,
        'dept_active': dept.is_active,
        'dept_order': dept.sort_order,
        'speciality': (ar and d.speciality_ar) or d.speciality_en or '',
        'qualification': (ar and d.qualification_ar) or d.qualification_en,
        'note': (ar and d.display_note_ar) or d.display_note_en,
        'photo': ({'small': p[480], 'large': p[800]} if (p := d.photo_urls()) else None),
        'photo_alt': (ar and d.photo_alt_ar) or d.photo_alt_en,
        'number': d.whatsapp_number,
        'ld_name': d.name_en,
        'ld_department': dept.name_en,
    }


def _settings(ar):
    s = DoctorsSettings.get_solo()
    texts = {f: (ar and getattr(s, f'{f}_ar')) or getattr(s, f'{f}_en') for f in TEXT_FIELDS}
    return {'texts': texts, 'rollover': s.schedule_rollover, 'week_starts_on': s.week_starts_on,
            'detail_pages': s.detail_pages_enabled}


def _load_raw(lang, now):
    ar = lang == 'ar'
    cutoff = schedule.schedule_date(now, time(0, 0)) - timedelta(days=EXPIRED_DAYS_KEPT)
    doctors = list(Doctor.objects.filter(is_published=True).select_related('department'))
    ids = [d.id for d in doctors]
    slot_rows = list(DoctorScheduleSlot.objects.filter(doctor_id__in=ids)
                     .filter(Q(period__isnull=True) | Q(period__is_active=True)).select_related('period'))
    rules, periods = _rules(slot_rows, ar)
    return {
        'doctors': [_doctor(d, ar) for d in doctors],
        'rules': rules,
        'periods': periods,
        'overrides': _overrides(ar, cutoff),
        'settings': _settings(ar),
        'default_number': default_whatsapp(),
    }


def _card(doc, raw, ui, today, index, lang):
    result = schedule.resolve(doc['id'], raw['rules'].get(doc['id'], []), raw['periods'], raw['overrides'], today)
    prefix = 'د. ' if lang == 'ar' else 'Dr. '
    name = prefix + doc['name']
    times = schedule.format_slots(result.slots, lang) if result.state == schedule.WORKING else []
    status = {schedule.OFF: ui['off_today'], schedule.NOT_SCHEDULED: ui['not_scheduled'],
              schedule.UNKNOWN: ui['unknown_schedule']}.get(result.state, '')
    number = doc['number'] or raw['default_number']
    enquire = details = None
    if number:
        message = (ui['doctor_wa_message'].replace('{doctor}', doc['name'])
                   .replace('{department}', doc['dept_label']).replace('{speciality}', doc['speciality']))
        enquire = build_wa_link(number, message)
    if raw['settings']['detail_pages']:
        details, details_external = f"{'/ar' if lang == 'ar' else ''}/doctors/{doc['slug']}/", False
    else:
        details, details_external = enquire, True
    return {
        'slug': doc['slug'],
        'dept_slug': doc['dept_slug'],
        'name': name,
        'dept_label': doc['dept_label'],
        'qualification': doc['qualification'],
        'note': doc['note'],
        'photo': doc['photo'],
        'alt': doc['photo_alt'] or f"{name}, {doc['dept_label']}",
        'times': times,
        'status': status,
        'result_note': result.note,
        'on_duty': schedule.is_on_duty(result),
        'enquire_href': enquire,
        'details_href': details,
        'details_external': details_external,
        'eager': index < 4,
    }


def get_doctors_section(lang, ui, now=None):
    """Template context for the section, or None when there is nothing to show (or the database is down)."""
    now = now or datetime.now(timezone.utc)
    key = cache_key(lang)
    raw = cache.get(key, MISSING)
    if raw is MISSING:
        try:
            raw = _load_raw(lang, now)
        except DatabaseError:
            logger.exception('Could not load the doctors section')
            return None
        cache.set(key, raw, CACHE_SECONDS)
    if not raw['doctors']:
        return None

    settings_ = raw['settings']
    today = schedule.schedule_date(now, settings_['rollover'])
    texts = settings_['texts']
    cards = [_card(d, raw, ui, today, i, lang) for i, d in enumerate(raw['doctors'])]
    chips, seen = [], set()
    for d in sorted(raw['doctors'], key=lambda d: d['dept_order']):
        if d['dept_active'] and d['dept_slug'] not in seen:
            seen.add(d['dept_slug'])
            chips.append({'slug': d['dept_slug'], 'label': d['dept_label']})
    return {
        'eyebrow': texts['eyebrow'] or ui['doctors_eyebrow'],
        'heading': texts['heading'] or ui['doctors_heading'],
        'subtitle': texts['subtitle'] or ui['doctors_subtitle'],
        'schedule_label': texts['schedule_label'] or ui['schedule_label'],
        'disclaimer': texts['disclaimer'] or ui['schedule_disclaimer'],
        'on_duty_label': texts['on_duty_label'] or ui['on_duty'],
        'enquire_label': texts['enquire_label'] or ui['doctor_enquire'],
        'details_label': texts['details_label'] or ui['doctor_details'],
        'chips': chips,
        'cards': cards,
        'schedule_date': today,
        'jsonld': [{'name': f"Dr. {d['ld_name']}", 'specialty': d['ld_department'],
                    'photo': d['photo']['large'].jpg if d['photo'] else ''} for d in raw['doctors']],
    }
