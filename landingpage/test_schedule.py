"""Pure resolver tests: no database."""
from datetime import date, datetime, time, timezone
from unittest import TestCase

from . import schedule as sc
from .schedule import DayRule, Override, Period, Slot

SAT = date(2026, 12, 5)  # a Saturday (weekday 5)
SUN, MON, FRI = date(2026, 12, 6), date(2026, 12, 7), date(2026, 12, 11)
UPDATED = datetime(2026, 1, 1, tzinfo=timezone.utc)


def work(weekday, *ranges, period=None):
    return DayRule(period, weekday, False, tuple(Slot(time(*a), time(*b)) for a, b in ranges))


def off(weekday, note='', period=None):
    return DayRule(period, weekday, True, (), note)


def override(id, d1, d2, *, all_doctors=False, doctors=(1,), is_off=True, slots=(), note='', updated=UPDATED):
    return Override(id, d1, d2, all_doctors, frozenset(doctors), is_off, tuple(slots), note, updated)


class ResolveTests(TestCase):
    def test_1_regular_working_day(self):
        r = sc.resolve(1, [work(6, ((9,), (13,)))], [], [], SUN)
        self.assertEqual((r.state, r.source), (sc.WORKING, 'regular'))
        self.assertEqual(sc.format_slots(r.slots)[0]['text'], '9 AM – 1 PM')

    def test_2_split_duty_keeps_order(self):
        r = sc.resolve(1, [work(0, ((9,), (13,)), ((17,), (21,)))], [], [], MON)
        self.assertEqual([s['text'] for s in sc.format_slots(r.slots)], ['9 AM – 1 PM', '5 PM – 9 PM'])

    def test_3_overnight_with_rollover_shows_previous_day(self):
        rules = [work(4, ((22,), (2,))), work(5, ((9,), (13,)))]
        now = datetime(2026, 12, 4, 21, 30, tzinfo=timezone.utc)  # Sat 00:30 in Riyadh (UTC+3)
        d = sc.schedule_date(now, time(4, 0))
        self.assertEqual(d.weekday(), 4)
        r = sc.resolve(1, rules, [], [], d)
        self.assertEqual(r.state, sc.WORKING)
        self.assertEqual(sc.format_slots(r.slots), [{'text': '10 PM – 2 AM', 'overnight': True}])

    def test_4_same_data_without_rollover_is_saturday(self):
        rules = [work(4, ((22,), (2,))), work(5, ((9,), (13,)))]
        now = datetime(2026, 12, 4, 21, 30, tzinfo=timezone.utc)
        d = sc.schedule_date(now, time(0, 0))
        self.assertEqual(d.weekday(), 5)
        self.assertEqual(sc.format_slots(sc.resolve(1, rules, [], [], d).slots)[0]['text'], '9 AM – 1 PM')

    def test_5_off_day_with_and_without_note(self):
        r = sc.resolve(1, [off(4, 'On leave until 20 Dec')], [], [], FRI)
        self.assertEqual((r.state, r.note), (sc.OFF, 'On leave until 20 Dec'))
        self.assertEqual(sc.resolve(1, [off(4)], [], [], FRI).note, '')

    def test_6_regular_schedule_without_that_weekday(self):
        self.assertEqual(sc.resolve(1, [work(0, ((9,), (13,)))], [], [], SAT).state, sc.NOT_SCHEDULED)

    def test_7_no_rows_is_unknown(self):
        self.assertEqual(sc.resolve(1, [], [], [], SAT).state, sc.UNKNOWN)

    def periods(self):
        return [Period(7, date(2026, 12, 1), date(2026, 12, 31))]

    def test_8_period_beats_regular(self):
        rules = [work(5, ((9,), (13,))), work(5, ((22,), (2,)), period=7)]
        r = sc.resolve(1, rules, self.periods(), [], SAT)
        self.assertEqual((r.state, r.source), (sc.WORKING, 'period'))
        self.assertTrue(r.slots[0].overnight)

    def test_9_period_without_own_slots_falls_back_to_regular(self):
        r = sc.resolve(1, [work(5, ((9,), (13,)))], self.periods(), [], SAT)
        self.assertEqual(r.source, 'regular')

    def test_10_period_slots_but_not_that_weekday(self):
        rules = [work(5, ((9,), (13,))), work(0, ((22,), (2,)), period=7)]
        r = sc.resolve(1, rules, self.periods(), [], SAT)
        self.assertEqual((r.state, r.source), (sc.NOT_SCHEDULED, 'period'))

    def test_11_custom_hours_override_beats_period(self):
        rules = [work(5, ((22,), (2,)), period=7)]
        o = override(1, SAT, SAT, is_off=False, slots=[Slot(time(10), time(12))], note='Special clinic')
        r = sc.resolve(1, rules, self.periods(), [o], SAT)
        self.assertEqual((r.state, r.source, r.note), (sc.WORKING, 'override', 'Special clinic'))
        self.assertEqual(sc.format_slots(r.slots)[0]['text'], '10 AM – 12 PM')

    def test_12_all_doctors_holiday_covers_doctor_without_schedule(self):
        o = override(1, SAT, SAT, all_doctors=True, doctors=(), note='Eid holiday')
        for doctor_id, rules in ((1, [work(5, ((9,), (13,)))]), (2, [])):
            r = sc.resolve(doctor_id, rules, [], [o], SAT)
            self.assertEqual((r.state, r.note), (sc.OFF, 'Eid holiday'))

    def test_13_doctor_specific_beats_all_doctors(self):
        everyone = override(1, SAT, SAT, all_doctors=True, doctors=(), note='Holiday')
        mine = override(2, SAT, SAT, is_off=False, slots=[Slot(time(9), time(10))], note='Duty')
        r = sc.resolve(1, [], [], [everyone, mine], SAT)
        self.assertEqual((r.state, r.note), (sc.WORKING, 'Duty'))

    def test_13b_most_recent_of_same_kind_wins(self):
        old = override(1, SAT, SAT, note='old', updated=datetime(2026, 1, 1, tzinfo=timezone.utc))
        new = override(2, SAT, SAT, note='new', updated=datetime(2026, 6, 1, tzinfo=timezone.utc))
        self.assertEqual(sc.resolve(1, [], [], [old, new], SAT).note, 'new')

    def test_15_override_boundaries_inclusive(self):
        o = override(1, SAT, SUN)
        rules = [work(0, ((9,), (13,)))]
        self.assertEqual(sc.resolve(1, rules, [], [o], SAT).source, 'override')
        self.assertEqual(sc.resolve(1, rules, [], [o], SUN).source, 'override')
        self.assertEqual(sc.resolve(1, rules, [], [o], MON).source, 'regular')

    def test_override_for_other_doctor_ignored(self):
        o = override(1, SAT, SAT, doctors=(2,))
        self.assertEqual(sc.resolve(1, [], [], [o], SAT).state, sc.UNKNOWN)

    def test_custom_hours_without_slots_is_unknown(self):
        self.assertEqual(sc.resolve(1, [], [], [override(1, SAT, SAT, is_off=False)], SAT).state, sc.UNKNOWN)

    def test_on_duty_only_when_working(self):
        self.assertTrue(sc.is_on_duty(sc.Result(sc.WORKING)))
        for state in (sc.OFF, sc.NOT_SCHEDULED, sc.UNKNOWN):
            self.assertFalse(sc.is_on_duty(sc.Result(state)))


class ValidateTests(TestCase):
    def rows(self, *items):
        return [(wd, False, time(*a), time(*b)) for wd, a, b in items]

    def test_16_overnight_overlaps_next_day_morning(self):
        self.assertTrue(sc.validate_slots(self.rows((4, (22,), (2,)), (5, (1,), (5,)))))

    def test_16_overnight_touching_next_slot_is_fine(self):
        self.assertEqual(sc.validate_slots(self.rows((4, (22,), (2,)), (5, (2,), (5,)))), [])

    def test_16_same_start_and_end_rejected(self):
        self.assertTrue(sc.validate_slots(self.rows((0, (9,), (9,)))))

    def test_16_more_than_three_slots_rejected(self):
        slots = [(0, (h,), (h + 1,)) for h in (6, 8, 10, 12)]
        self.assertTrue(sc.validate_slots(self.rows(*slots)))
        self.assertEqual(sc.validate_slots(self.rows(*slots[:3])), [])

    def test_16_off_and_working_same_day_rejected(self):
        rows = [(0, True, None, None), (0, False, time(9), time(13))]
        self.assertTrue(sc.validate_slots(rows))

    def test_16_week_wrap_sunday_into_monday(self):
        self.assertTrue(sc.validate_slots(self.rows((6, (22,), (2,)), (0, (1,), (5,)))))

    def test_16_same_day_overlap_rejected(self):
        self.assertTrue(sc.validate_slots(self.rows((0, (9,), (13,)), (0, (12,), (15,)))))

    def test_missing_times_rejected(self):
        self.assertTrue(sc.validate_slots([(0, False, None, None)]))


class FormatTests(TestCase):
    def test_17_english(self):
        self.assertEqual([sc.format_time(time(h, m)) for h, m in ((9, 0), (12, 0), (0, 0), (9, 30), (13, 0))],
                         ['9 AM', '12 PM', '12 AM', '9:30 AM', '1 PM'])

    def test_17_arabic(self):
        out = sc.format_slots([Slot(time(9), time(13)), Slot(time(22), time(2))], 'ar')
        self.assertEqual(out[0]['text'], '٩ ص – ١ م')
        self.assertEqual(out[1], {'text': '١٠ م – ٢ ص', 'overnight': True})

    def test_schedule_date_uses_riyadh_time(self):
        now = datetime(2026, 12, 4, 21, 30, tzinfo=timezone.utc)  # 00:30 Saturday in Riyadh
        self.assertEqual(sc.schedule_date(now, time(0, 0)), date(2026, 12, 5))
        self.assertEqual(sc.schedule_date(now, time(4, 0)), date(2026, 12, 4))
