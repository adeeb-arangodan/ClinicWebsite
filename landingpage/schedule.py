"""Doctor schedule engine: pure Python, no Django imports, so it can be tested without a database.

Weekdays are 0=Monday ... 6=Sunday (as `date.weekday()`). A slot whose end is earlier than its start
ends on the next calendar day and belongs to the weekday it starts on.
"""
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

WORKING, OFF, NOT_SCHEDULED, UNKNOWN = 'working', 'off', 'not_scheduled', 'unknown'

MINUTES_PER_DAY = 1440
MAX_WORKING_SLOTS = 3
CLINIC_TZ = 'Asia/Riyadh'
ARABIC_DIGITS = str.maketrans('0123456789', '٠١٢٣٤٥٦٧٨٩')


@dataclass(frozen=True)
class Slot:
    start: time
    end: time  # end < start means the slot ends the next day
    note: str = ''

    @property
    def overnight(self):
        return self.end < self.start


@dataclass(frozen=True)
class DayRule:
    period_id: int | None  # None = regular schedule
    weekday: int
    off: bool
    slots: tuple = ()
    note: str = ''


@dataclass(frozen=True)
class Period:
    id: int
    date_from: date
    date_to: date


@dataclass(frozen=True)
class Override:
    id: int
    date_from: date
    date_to: date
    all_doctors: bool
    doctor_ids: frozenset
    off: bool
    slots: tuple
    note: str
    updated: datetime


@dataclass(frozen=True)
class Result:
    state: str
    slots: tuple = ()
    note: str = ''
    source: str = 'none'  # override | period | regular | none


def schedule_date(now, rollover, tz=CLINIC_TZ):
    """The date whose schedule is "today": clinic-local time minus the rollover offset."""
    local = now.astimezone(ZoneInfo(tz))
    return (local - timedelta(hours=rollover.hour, minutes=rollover.minute)).date()


def resolve(doctor_id, rules, periods, overrides, d):
    """Today's schedule for one doctor: override, then active period (if the doctor has slots in it), then regular."""
    hits = [o for o in overrides if o.date_from <= d <= o.date_to and (o.all_doctors or doctor_id in o.doctor_ids)]
    if hits:
        specific = [o for o in hits if not o.all_doctors] or hits
        o = max(specific, key=lambda o: (o.updated, o.id))
        if o.off:
            return Result(OFF, (), o.note, 'override')
        if not o.slots:
            return Result(UNKNOWN, (), o.note, 'override')
        return Result(WORKING, o.slots, o.note, 'override')
    period = next((p for p in periods if p.date_from <= d <= p.date_to), None)
    if period and any(r.period_id == period.id for r in rules):
        return _day(rules, period.id, d.weekday(), 'period')
    if any(r.period_id is None for r in rules):
        return _day(rules, None, d.weekday(), 'regular')
    return Result(UNKNOWN)


def _day(rules, period_id, weekday, source):
    day = [r for r in rules if r.period_id == period_id and r.weekday == weekday]
    if not day:
        return Result(NOT_SCHEDULED, (), '', source)
    if any(r.off for r in day):
        return Result(OFF, (), next(r.note for r in day if r.off), source)
    return Result(WORKING, tuple(s for r in day for s in r.slots), '', source)


def is_on_duty(result):
    return result.state == WORKING


def _minutes(t):
    return t.hour * 60 + t.minute


def validate_slots(rows):
    """Check one schedule (one doctor and period, or one override).

    `rows` is a list of (weekday, is_off, start, end). Returns a list of error messages (empty = valid).
    Slots are intervals on a circular week timeline, so Sunday 10 PM-2 AM overlaps Monday 1 AM-5 AM.
    """
    errors = []
    working = {}
    off_days = set()
    for weekday, is_off, start, end in rows:
        if is_off:
            off_days.add(weekday)
            continue
        if start is None or end is None:
            errors.append('A working slot needs a start and an end time.')
        elif start == end:
            errors.append('A slot cannot start and end at the same time.')
        else:
            working.setdefault(weekday, []).append((start, end))
    for weekday in sorted(off_days & set(working)):
        errors.append(f'Day {weekday}: a day cannot be both off and working.')
    for weekday, slots in working.items():
        if len(slots) > MAX_WORKING_SLOTS:
            errors.append(f'No more than {MAX_WORKING_SLOTS} working slots per day.')
    week = 7 * MINUTES_PER_DAY
    spans = []
    for weekday, slots in working.items():
        for start, end in slots:
            begin = weekday * MINUTES_PER_DAY + _minutes(start)
            spans.append((begin, (_minutes(end) - _minutes(start)) % MINUTES_PER_DAY))
    for i, (s1, d1) in enumerate(spans):
        for s2, d2 in spans[i + 1:]:
            if (s2 - s1) % week < d1 or (s1 - s2) % week < d2:
                errors.append('Two slots overlap (an overnight slot runs into the next day).')
    return list(dict.fromkeys(errors))


def format_time(t, lang='en'):
    hour = t.hour % 12 or 12
    text = f'{hour}' if t.minute == 0 else f'{hour}:{t.minute:02d}'
    if lang == 'ar':
        return f'{text} {"ص" if t.hour < 12 else "م"}'.translate(ARABIC_DIGITS)
    return f'{text} {"AM" if t.hour < 12 else "PM"}'


def format_slots(slots, lang='en'):
    """[{'text': '9 AM – 1 PM', 'overnight': False}, ...] in the given order."""
    return [{'text': f'{format_time(s.start, lang)} – {format_time(s.end, lang)}', 'overnight': s.overnight}
            for s in slots]
