# Spec: "Our Doctors" section (filter, slider, today's schedule)

Status: draft for implementation. Scope: spec only. App: `landingpage`. Reference design: `Capture.PNG` (eyebrow, H2, subtitle, department chips, "On duty today" checkbox, 4 portrait cards with Enquire button, circular arrows).

Replaces the placeholder `partials/section_doctors.html` (which reads the hard-coded `SITE['doctors']` list) and removes that list from `views.SITE` once the section is database-driven.

## 0. Corrections to the request (repo reality)
- `ClinicContact` **no longer exists** (removed in migration `0005`). The clinic's default WhatsApp number is `default_whatsapp()` in `landingpage/serviceenquiry.py` (Info strip WhatsApp slot, else Phone slot). This spec reuses it. The settings singleton for this section is therefore a **new** model `DoctorsSettings` (section 4.7).
- The "Safa Docs" photo folder was not found in the workspace; photo import is specified as a command that takes a folder path (section 12).
- Project timezone is `UTC` today (`TIME_ZONE = 'UTC'`, `USE_TZ = True`). The resolver never uses `localtime()` defaults; it converts explicitly to `Asia/Riyadh` (`zoneinfo.ZoneInfo('Asia/Riyadh')`).

## 1. Goal
A section with eyebrow, H2, subtitle, department chips, an "On duty today" toggle and a horizontal doctor slider. "View all" turns the slider into a wrapped grid. Doctors, departments and schedules (weekly, seasonal, date overrides) live in the database and are edited in Django admin. Each card shows only today's schedule, computed server-side. Each card has "More details" (detail page for SEO; until it exists it behaves like "Enquire") and "Enquire" (pre-filled WhatsApp message about the doctor).

## 2. Placement and files
| Item | Path / decision |
|---|---|
| Position | `index.html`: replaces the existing `{% include "partials/section_doctors.html" %}` (same position after services). Navbar already links `#doctors`; keep |
| Partials | `landingpage/templates/partials/section_doctors.html`, `partials/doctor_card.html` |
| CSS / JS | `static/css/doctors.css`, `static/js/doctors.js` (deferred, under 4 KB, no framework); both linked only when the section renders |
| Models, admin, migrations | `landingpage/models.py` (or a `models_doctors.py` imported from it if the file gets too long), `admin.py`, migrations `0007_*` (schema) and `0008_*` (seed) |
| Resolver | `landingpage/schedule.py`: **pure Python, no Django imports** (dataclasses in, dataclass out); unit-testable without a database |
| Builder | `landingpage/doctors.py`: `get_doctors_section(lang, ui, now=None)` loads cached raw data, calls the resolver per doctor, returns the template context or `None` |
| Template access | the view puts `doctors_section` in the context (same as `service_section`); no template tag |
| WhatsApp helper | refactor `serviceenquiry.py` to expose `build_wa_link(number, message)` and keep `default_whatsapp()` there; Doctors imports both. No duplicated encoding or fallback logic |
| Strings | `UI` dict in `views.py` for button labels and weekday names; editable section texts in `DoctorsSettings` |

## 3. Visual design (from screenshot)
- Eyebrow: uppercase teal 12px label, letter-spacing .14em, short leading dash (`::before`, 18px line).
- H2 "Meet your doctors." large (clamp 2rem to 3rem), dark navy `#0d3a4a`; subtitle muted `#4a6670`.
- Chips: pill buttons, 40px high; "All" first; active = filled dark teal `#0b5c6b` with white text; inactive = white, 1px `#cfe0e4` border. One brand colour for every department (no per-department colours). Row scrolls horizontally (`overflow-x: auto`, `scroll-snap-type: x proximity`, thin scrollbar).
- "On duty today": checkbox plus label below the chips.
- Card: white, radius 18px, soft shadow, `overflow: hidden`. Photo on top at aspect ratio 4:5 (`object-fit: cover; object-position: center 20%`). Body: name (bold, `Dr. `/`د. ` prefix, H3), department (green `#0b8a6a`), qualification (muted), "Today's schedule" block, disclaimer (small muted), display note (only when not empty), buttons.
- Buttons: "Enquire" filled gradient (`#0b7f9a` to `#0b8a6a`, white text, small arrow icon, radius 12px, min-height 48px); "More details" outline (1px teal border, teal text). In the screenshot the card shows a single wide button; with two buttons they sit side by side (stack below 360px).
- Slider arrows: 44px white circles with shadow, vertically centred on the photo area, at the inline start and end edges.
- Variables on `.doctors` (all colours, radii, spacing, shadows, transition 180ms): `--dr-ink, --dr-muted, --dr-teal, --dr-green, --dr-chip-bg, --dr-chip-border, --dr-chip-tint, --dr-card-radius, --dr-card-shadow, --dr-card-shadow-hover, --dr-gap, --dr-transition`.
- CSS logical properties only (`margin-inline`, `inset-inline-*`, `text-align: start`).

### Responsive table
| Breakpoint | Slider cards visible | Grid ("View all") columns | Notes |
|---|---|---|---|
| < 576px | 1 (about 85% width, next card peeks) | 1 | chips scroll; buttons stack |
| 576-991px | 2 | 2 | |
| >= 992px | 4 | 4 | container max 1240px |

## 4. Data model

### ER outline
```
Department 1---* Doctor 1---* DoctorScheduleSlot *---0..1 SchedulePeriod
ScheduleOverride *---* Doctor            (M2M; or applies_to_all_doctors)
ScheduleOverride 1---* ScheduleOverrideSlot
DoctorsSettings (singleton)
```

### 4.1 `Department`
| Field | Type | Rules |
|---|---|---|
| `name_en` | CharField(80) | required |
| `name_ar` | CharField(80), blank | required while any published doctor belongs to it |
| `slug` | SlugField, unique | auto from `name_en`, editable |
| `sort_order` | PositiveIntegerField, default 0 | |
| `is_active` | BooleanField, default True | inactive departments are not shown as chips; their doctors still appear under "All" |

### 4.2 `Doctor`
| Field | Type | Rules |
|---|---|---|
| `name_en`, `name_ar` | CharField(100) | without "Dr."; Arabic required when published |
| `slug` | SlugField, unique | auto from `name_en` (e.g. `mohammed-kamal`), editable; used by the detail URL |
| `department` | ForeignKey(Department, PROTECT) | one department per doctor (open question 1) |
| `speciality_en/ar` | CharField(120), blank | detail page only |
| `qualification_en/ar` | CharField(160) | card; Arabic required when published |
| `display_note_en/ar` | CharField(160), blank | card, only when not empty |
| `is_published` | BooleanField, default False | false = appears nowhere (card, detail page, sitemap, JSON-LD) |
| `photo` | ImageField, blank | see photo rules below |
| `photo_alt_en/ar` | CharField(150), blank | default alt: `Dr. {name}, {department}` / `د. {name}، {department}` |
| `sort_order` | PositiveIntegerField, default 0 | |
| `whatsapp_number` | CharField(15), blank | normalised by `normalize_whatsapp`; blank = clinic default |
| `bio_en/ar` | TextField, blank | detail page |
| `years_of_experience` | PositiveSmallIntegerField, null | detail page |
| `languages_spoken` | CharField(150), blank | e.g. "English, Arabic, Urdu" (free text, single value per language not needed) |
| `registration_number` | CharField(50), blank | detail page only; shown only if staff fill it (open question) |
| `meta_title_en/ar`, `meta_description_en/ar` | CharField(70/160), blank | detail page; fall back to generated text |
| `created_at`, `updated_at` | DateTimeField | |

No `is_available` / `unavailable_reason`: unavailability lives in schedules.

Photo rules: recommended upload 1200x1500 px (ratio 4:5), minimum 800x1000, max 5 MB, JPEG/PNG/WebP; validate ratio 0.8 +/- 0.05. On save generate variants like `Slide` does (`imaging.make_variants`): widths 480 and 800, formats AVIF, WebP, JPEG into `MEDIA_ROOT/doctors/<slug>-<width>.<ext>`; delete variants on photo change or doctor delete. No photo: neutral silhouette placeholder in static. `<picture>` with `srcset`/`sizes`, explicit `width="800" height="1000"`; first four cards `loading="eager"` (the first row), the rest `lazy`, `decoding="async"`.

### 4.3 `SchedulePeriod` (seasonal schedule)
| Field | Type | Rules |
|---|---|---|
| `name_en`, `name_ar` | CharField(80) | e.g. "Ramadan 1448" / "رمضان ١٤٤٨" |
| `date_from`, `date_to` | DateField | `date_to >= date_from` |
| `is_active` | BooleanField, default True | |

Rule chosen: **periods must not overlap** each other (validated in `clean()` across active periods). Justification: no priority field, one active period per date, predictable for staff. Ramadan dates move each year; staff edit the dates (no Hijri detection, out of scope).

### 4.4 `DoctorScheduleSlot` (TabularInline on Doctor)
| Field | Type | Rules |
|---|---|---|
| `doctor` | ForeignKey(Doctor, CASCADE) | |
| `period` | ForeignKey(SchedulePeriod, null, blank, CASCADE) | null = Regular schedule (column labelled "Period", blank shows "Regular") |
| `weekday` | PositiveSmallIntegerField(0-6) | stored 0=Monday ... 6=Sunday; displayed in the order set by `DoctorsSettings.week_starts_on` |
| `slot_type` | CharField: `working` / `off` | |
| `start_time`, `end_time` | TimeField, null | required for working, empty for off |
| `note_en/ar` | CharField(120), blank | |
| `sort_order` | PositiveSmallIntegerField, default 0 | orders slots within a day |

### 4.5 `ScheduleOverride` and `ScheduleOverrideSlot`
| Field | Type | Rules |
|---|---|---|
| `date_from`, `date_to` | DateField | single day = same value; `date_to >= date_from` |
| `applies_to_all_doctors` | BooleanField | clinic-wide holiday needs one record |
| `doctors` | ManyToManyField(Doctor, blank) | required when not all doctors; one record may cover several doctors sharing the same change |
| `mode` | CharField: `off` / `custom_hours` | |
| `note_en/ar` | CharField(120), blank | "Eid holiday", "On leave", "Conference" |
| `is_active` | BooleanField, default True | |
| `ScheduleOverrideSlot`: `override` FK, `start_time`, `end_time`, `sort_order` | inline | only for `custom_hours`; same slot rules as 4.6 |

A doctor whose hours differ from the others gets their own override.

### 4.6 Slot rules (DoctorScheduleSlot and ScheduleOverrideSlot)
- Up to **3 working slots per day** (split duty, e.g. 1 PM-5 PM and 10 PM-2 AM).
- `end_time < start_time` means the slot ends the next calendar day (e.g. 4 PM-1 AM). `end_time == start_time` is invalid. The slot belongs to the weekday it **starts** on; the table and card show "(+1 day)" / "(+١ يوم)".
- Overlap validation treats each slot as an interval on a continuous **week** timeline: `start = weekday*1440 + minutes(start_time)`, `end = start + duration` where `duration = (end - start) mod 1440` (and 1440 is not allowed); intervals are compared modulo `7*1440`, so Sunday 10 PM-2 AM overlaps Monday 1 AM-5 AM and Sunday-night shifts wrap into Monday. Checked per `(doctor, period)`.
- A day is either one `off` row or one or more `working` rows, never both; a day with no rows means "no schedule set".
- Override slots are one-day intervals applied to each date of the range; overnight rules are the same (the end belongs to the next day, which is shown as "(+1 day)" and is not itself overridden).
- Validation runs in the inline formset `clean()` (all rows of the doctor at once) and in model `clean()` for single-row edits.

### 4.7 `DoctorsSettings` (singleton): decision
Chosen: **a new singleton `DoctorsSettings`** (fixed `pk=1`, `get_solo()` cached under `doctors_settings`, admin without add/delete), not `ClinicContact` (gone) and not extra `InfoSlot` rows (whose headings are fixed in code and whose purpose is the info strip). It also keeps schedule-engine settings next to the strings that describe them.

| Field | Type | Default / rule |
|---|---|---|
| `eyebrow_en/ar`, `heading_en/ar`, `subtitle_en/ar` | CharField | "Our medical team", "Meet your doctors.", "Find a doctor by speciality and contact us to confirm their availability." (+ Arabic); blank = built-in text |
| `schedule_label_en/ar` | CharField | "Today's schedule" |
| `disclaimer_en/ar` | CharField(200) | "Schedule may change subject to emergency situations. Please check by enquiry." |
| `on_duty_label_en/ar` | CharField | "On duty today" |
| `enquire_label_en/ar`, `details_label_en/ar` | CharField | "Enquire about appointment", "More details" |
| `schedule_rollover` | TimeField | `00:00`; allowed 00:00-06:00 (warn above 03:00) |
| `week_starts_on` | SmallIntegerField choices | Saturday (open question 2) |
| `detail_pages_enabled` | BooleanField | False (the `DOCTOR_DETAIL_PAGES_ENABLED` switch) |

Rollover help text: "The day changes at this time instead of midnight. Set 04:00 in Ramadan so an overnight shift (10 PM-2 AM) still shows as today until 4 AM. Normally leave 00:00."

## 5. Resolving "today's schedule"
Schedule date: `schedule_date = (now_in_Asia_Riyadh - rollover_as_timedelta).date()`, computed once per request (`now` injectable for tests). It drives the card, the "On duty today" flag and the highlighted row on the detail page.

For doctor X and date D (first match wins):
1. **Override**: active overrides with `date_from <= D <= date_to` that apply to X (listed, or `applies_to_all_doctors`). A doctor-specific override beats an all-doctors override; if several of the same kind match, the most recently updated wins (admin warns about such overlaps). `off` gives state OFF with the note; `custom_hours` gives WORKING with the override slots and the note.
2. **Active period** P with `date_from <= D <= date_to` in which X has **any** slot: use X's slots of P for `weekday(D)`. A weekday with no row inside P gives NOT_SCHEDULED (no fallback to Regular: it avoids mixing the two schedules). If X has no slots at all in P, go to step 3.
3. **Regular**: X's slots with `period is null` for `weekday(D)`: working slots give WORKING, an off row gives OFF (with its note), no row gives NOT_SCHEDULED.
4. X has no slots at all (regular or period): UNKNOWN ("Please confirm with clinic").

Note: step 4 applies only when X has no schedule rows of any kind; a doctor who has a regular schedule but no row for D's weekday is NOT_SCHEDULED. An all-doctors override applies even to doctors with no schedule (step 1 precedes step 4).

### Card display decision table
| Resolved result | Card shows |
|---|---|
| WORKING, one or more slots | times ordered by `sort_order`: "9 AM – 1 PM, 5 PM – 9 PM"; overnight slot: "10 PM – 2 AM (+1 day)" |
| OFF with note | "Off today" + the note (e.g. "On leave until 20 Dec") |
| OFF without note | "Off today" |
| NOT_SCHEDULED | "Not scheduled today" |
| UNKNOWN | "Please confirm with clinic" |

Label: "Today's schedule" (AR: "جدول اليوم"). Directly beneath, on every card, the muted disclaimer. Slots that already ended today still show (full day's times).

### Resolver pseudo-code (`landingpage/schedule.py`, pure)
```python
@dataclass(frozen=True)
class Slot:     start: time; end: time; note: str = ''          # end < start => overnight
@dataclass(frozen=True)
class DayRule:  period_id: int | None; weekday: int; off: bool; slots: tuple[Slot, ...]; note: str
@dataclass(frozen=True)
class Override: id: int; date_from: date; date_to: date; all_doctors: bool; doctor_ids: frozenset
                off: bool; slots: tuple[Slot, ...]; note: str; updated: datetime
@dataclass(frozen=True)
class Period:   id: int; date_from: date; date_to: date
@dataclass(frozen=True)
class Result:   state: str  # WORKING | OFF | NOT_SCHEDULED | UNKNOWN
                slots: tuple[Slot, ...]; note: str; source: str  # override | period | regular | none

def schedule_date(now_utc, rollover: time, tz='Asia/Riyadh') -> date:
    local = now_utc.astimezone(ZoneInfo(tz))
    return (local - timedelta(hours=rollover.hour, minutes=rollover.minute)).date()

def resolve(doctor_id, rules: list[DayRule], periods: list[Period], overrides: list[Override], d: date) -> Result:
    # 1 override
    hits = [o for o in overrides if o.date_from <= d <= o.date_to and (o.all_doctors or doctor_id in o.doctor_ids)]
    if hits:
        specific = [o for o in hits if not o.all_doctors] or hits
        o = max(specific, key=lambda o: o.updated)
        return Result(OFF if o.off else WORKING, () if o.off else o.slots, o.note, 'override')
    wd = d.weekday()
    # 2 period
    period = next((p for p in periods if p.date_from <= d <= p.date_to), None)
    if period and any(r.period_id == period.id for r in rules):
        return _day(rules, period.id, wd, 'period')
    # 3 regular, 4 nothing
    if any(r.period_id is None for r in rules):
        return _day(rules, None, wd, 'regular')
    return Result(UNKNOWN, (), '', 'none')

def _day(rules, period_id, wd, source):
    day = [r for r in rules if r.period_id == period_id and r.weekday == wd]
    if not day: return Result(NOT_SCHEDULED, (), '', source)
    if day[0].off: return Result(OFF, (), day[0].note, source)
    return Result(WORKING, tuple(s for r in day for s in r.slots), '', source)

def is_on_duty(result): return result.state == WORKING
```
Formatting lives in `landingpage/doctors.py` (`format_slots(slots, lang)`), also pure/testable.

### Time and number formatting
- English: 12-hour, "9 AM", "9:30 AM", "12 PM" (noon), "12 AM" (midnight); range "9 AM – 1 PM" (en dash with spaces); multiple ranges joined by ", ".
- Arabic: "٩ ص – ١ م" (ص/م markers), Arabic-Indic digits via existing `arabic_digits` (consistent with the info strip decision); overnight marker "(+١ يوم)".
- Each range is wrapped in `<bdi dir="ltr">` so it stays left-to-right inside RTL text; the "(+1 day)" marker sits outside the `bdi`.
- Weekday names from `UI` (AR: السبت، الأحد، الاثنين، الثلاثاء، الأربعاء، الخميس، الجمعة).

### Page left open past rollover
Default: the card stays stale until reload (no JS refresh). Open question 6 covers a tiny JS refresh.

## 6. "On duty today"
- Server-rendered `data-on-duty-today="true|false"` per card (`true` only for state WORKING; split and overnight count, off, not scheduled and unknown do not).
- Client-side filter combines with the department chip (both must match; "All" ignores the department).
- Empty state: "No doctors match your filters." (live region, plus a "Clear filters" button).
- Announcement: a visually hidden `role="status" aria-live="polite"` region, text "Showing 4 doctors" (AR: "عرض ٤ أطباء"), updated after each filter change.
- No-JS: the whole control bar (chips and toggle) is hidden until the script runs (`hidden` removed by JS), and all cards stay visible in the scrollable row.
- Out of scope: "on duty right now".

## 7. Filter, slider and View all
### Behaviour
- Chips come from active departments with at least one published doctor; "All" first. Chips are `<button aria-pressed>`; the active chip scrolls into view in the chip row.
- A chip click filters the cards (no reload) and scrolls the slider to its start.
- All published doctors are rendered in the initial HTML, each `<li>` tagged `data-department="<slug>"`, `data-doctor-slug`, `data-on-duty-today`. After a filter action the script marks non-matching cards with `hidden` and `inert` (not at initial load).
- Slider: native `overflow-x: auto` + `scroll-snap-type: x mandatory`, arrows call `scrollBy` one card width; prev/next `disabled` at the ends; arrows hidden when everything fits; no autoplay; touch swipe is native; arrows labelled "Previous doctors" / "Next doctors" (AR: "الأطباء السابقون" / "الأطباء التاليون"). RTL: `scrollLeft` is negative in RTL browsers; the script uses `scrollBy({left: dir * width})` with `dir = -1` for next in RTL and normalises the "at start/end" tests.
- Always-on motion: smooth scrolling by script is not used (jump via `scrollTo`+CSS `scroll-behavior` is ignored when OS animations are off), so arrows use a short CSS-free `scrollBy({behavior:'smooth'})` and accept an instant jump when the OS disables smooth scrolling.

### Slider vs grid decision table
| State | Layout | Arrows | Button label | Notes |
|---|---|---|---|---|
| Slider, any filters | one row, snap scroll | visible if cards overflow | "View all" (`aria-expanded="false"`) | |
| Grid ("View all" pressed) | wrapped grid 4/2/1 columns, no horizontal scroll | hidden | "Show less" (`aria-expanded="true"`) | respects active filters; focus stays on the button; page scroll position unchanged |
| Filter changes while in grid | grid re-flows | hidden | unchanged | |
| Filter changes while in slider | slider scrolls to start | recomputed | unchanged | |
| Zero matches | empty state message | hidden | button hidden | |

## 8. Hover and animation (CSS only; no `prefers-reduced-motion` rule or media query anywhere in `doctors.css`)
| Element | On hover / focus | Transition |
|---|---|---|
| Chip | lift 2px, fill `--dr-chip-tint`, border darkens; active chip stays fully filled | 150-200 ms |
| Card (`:hover`, `:focus-within`) | lift 4px, shadow deepens, photo scale 1.03 (clipped by `overflow: hidden`) | 180 ms |
| Buttons | lift 1-2px, arrow nudges (+2px, -2px; mirrored in RTL via `--dr-dir`) | 150 ms |
All movements are small; no spins or parallax. Visible 3px focus ring (`outline`) on chips, checkbox, arrows, buttons and links.

## 9. Buttons and WhatsApp
- **Enquire**: `https://wa.me/<number>?text=<message>` built in the builder with the shared `build_wa_link`. Number: `doctor.whatsapp_number` (normalised), else `default_whatsapp()`; if neither, the Enquire button is hidden for that doctor. `target="_blank" rel="noopener noreferrer"`.
- Default message (editable in the future; fixed in `UI` for now): EN `Hello, I would like to enquire about an appointment with Dr. {doctor} ({department}).`; AR `مرحباً، أود الاستفسار عن موعد مع د. {doctor} ({department}).`. Placeholders `{doctor}`, `{department}`, `{speciality}`; replaced with `str.replace` using the active-language names; `quote(message, safe='')`.
- Sample URLs (default number `966566331262`):
  - EN: `https://wa.me/966566331262?text=Hello%2C%20I%20would%20like%20to%20enquire%20about%20an%20appointment%20with%20Dr.%20Mohammed%20Kamal%20%28General%20Medicine%29.`
  - AR (محمد كمال، الطب العام): `https://wa.me/966566331262?text=%D9%85%D8%B1%D8%AD%D8%A8%D8%A7%D9%8B%D8%8C%20%D8%A3%D9%88%D8%AF%20%D8%A7%D9%84%D8%A7%D8%B3%D8%AA%D9%81%D8%B3%D8%A7%D8%B1%20%D8%B9%D9%86%20%D9%85%D9%88%D8%B9%D8%AF%20%D9%85%D8%B9%20%D8%AF.%20%D9%85%D8%AD%D9%85%D8%AF%20%D9%83%D9%85%D8%A7%D9%84%20%28%D8%A7%D9%84%D8%B7%D8%A8%20%D8%A7%D9%84%D8%B9%D8%A7%D9%85%29.`
- **More details**: href is `/doctors/<slug>/` (AR: `/ar/doctors/<slug>/`) when `DoctorsSettings.detail_pages_enabled` is true, else the same WhatsApp link as Enquire (same attributes). One builder switch: the card context carries `details_href` and `details_external`; the template has no condition on the flag. If the flag is off and no number exists, More details is hidden too.

## 10. Detail page contract (not implemented here)
- URLs: `/doctors/<slug>/` and `/ar/doctors/<slug>/` (consistent with `/` and `/ar/`); unknown or unpublished slug returns 404; `DOCTOR_DETAIL_PAGES_ENABLED` off means the routes are not registered (404).
- View context: doctor (localised), department, `schedule_date`, today's `Result`, regular weekly rows, active period and its rows, upcoming changes (overrides within the next 30 days that affect this doctor, e.g. "10-20 Dec: On leave"), disclaimer, display note, WhatsApp link, `canonical_url`, `url_en`, `url_ar`.
- Fields read: all Doctor fields in 4.2 plus schedules and settings.
- Markup: weekly schedule as a real `<table>` (`<th scope="col">` Day / Times / Note, `<th scope="row">` per day) ordered by `week_starts_on`; today's row highlighted via the rollover rule (`aria-current="date"`); period table with name and dates; upcoming-changes list.
- SEO: unique `<title>` and meta description (from meta fields, else generated), H1 = "Dr. {name}", canonical, hreflang en/ar/x-default, breadcrumb (Home > Doctors > name) in JSON-LD, `Physician` JSON-LD (name, image, `medicalSpecialty`, `worksFor` the clinic `@id`), inclusion in `sitemap.xml` with hreflang alternates, excluded when unpublished.

## 11. Arabic / bilingual
- Every text has an `_ar` counterpart; language switches names, "Dr." prefix ("د."), schedule text, "(+1 day)", disclaimer, WhatsApp message, weekday names and chip labels.
- RTL: slider scrolls right to left, arrows swap sides and glyphs mirror (`scaleX(-1)` under `[dir="rtl"]`), chip row direction flips, card text aligns to the start (right); logical properties only.
- Eyebrow `text-transform: none; letter-spacing: 0` under `[lang="ar"]`.
- `lang` and `dir` follow the page language and are repeated on the section.
- Proposed Arabic UI strings (to be reviewed by a native speaker):

| Key | English | Arabic |
|---|---|---|
| eyebrow | Our medical team | فريقنا الطبي |
| heading | Meet your doctors. | تعرّف على أطبائنا. |
| subtitle | Find a doctor by speciality and contact us to confirm their availability. | ابحث عن طبيب حسب التخصص وتواصل معنا لتأكيد مواعيده. |
| all | All | الكل |
| on duty | On duty today | المناوبون اليوم |
| schedule label | Today's schedule | جدول اليوم |
| disclaimer | Schedule may change subject to emergency situations. Please check by enquiry. | قد يتغير الجدول بسبب الحالات الطارئة. يرجى التأكد عبر الاستفسار. |
| off | Off today | إجازة اليوم |
| not scheduled | Not scheduled today | غير مجدول اليوم |
| unknown | Please confirm with clinic | يرجى التأكد من العيادة |
| overnight | (+1 day) | (+١ يوم) |
| enquire | Enquire about appointment | استفسر عن موعد |
| details | More details | المزيد من التفاصيل |
| view all / less | View all / Show less | عرض الكل / عرض أقل |
| empty | No doctors match your filters. | لا يوجد أطباء مطابقون. |
| count | Showing {n} doctors | عرض {n} أطباء |
| prev / next | Previous doctors / Next doctors | الأطباء السابقون / الأطباء التاليون |

Seed departments (AR): General Medicine الطب العام; Internal Medicine الباطنية; Family Medicine طب الأسرة; Dental Health صحة الأسنان; Obstetrics & Gynecology النساء والتوليد; Orthopedic العظام; General Surgery الجراحة العامة.

## 12. Seed data (data migration `0008`; all values placeholders to be confirmed)
| Doctor (EN) | Department | Qualification (placeholder) |
|---|---|---|
| Mohammed Kamal | General Medicine | TODO: MBBS, ... |
| Mohammed Salim Khan | Dental Health | TODO: BDS, ... |
| Regi Kurian | General Surgery | TODO: MS, ... |
| Sajith Mohanan | Dental Health | TODO: BDS, ... |
Arabic names are transliteration drafts (محمد كمال، محمد سليم خان، ريجي كوريان، ساجيث موهانان), to be reviewed. All four seeded `is_published=True`, no own WhatsApp number, empty display note.

Sample schedules:
- Mohammed Kamal, regular: Sat-Mon split duty 9 AM-1 PM and 5 PM-9 PM; Tue-Thu 9 AM-1 PM; Fri off (note "Weekly off").
- Mohammed Salim Khan, period "Ramadan (placeholder dates)" 2027-02-08 to 2027-03-09 (active): Sat-Thu 10 PM-2 AM (overnight); Fri off. He also has a regular schedule (Sat-Thu 4 PM-9 PM).
- One override: Regi Kurian, off, 2026-12-10 to 2026-12-20, note "On leave until 20 Dec".
- Sajith Mohanan: no schedule (card shows "Please confirm with clinic").

Photos: the three existing `static/img/doctors/doctor-*.jpg` stay as placeholders for the seed (not uploaded to `media/`). A management command `import_doctor_photos <folder>` matches files named `<slug>.jpg|png|webp` (case-insensitive) to doctors, assigns them through the model so variants are generated, and skips doctors that already have a photo. The location of the "Safa Docs" folder must be provided (open question 12).

## 13. HTML structure outline
```html
<section id="doctors" class="doctors" aria-labelledby="doctors-title" lang dir>
  <div class="container">
    <p class="dr-eyebrow">Our medical team</p>
    <h2 id="doctors-title" class="dr-title">Meet your doctors.</h2>
    <p class="dr-subtitle">...</p>
    <div class="dr-controls" hidden>                       <!-- shown by JS -->
      <div class="dr-chips" role="group" aria-label="Departments">
        <button type="button" class="dr-chip" aria-pressed="true" data-department="all">All</button> ...
      </div>
      <label class="dr-duty"><input type="checkbox" id="dr-on-duty"> On duty today</label>
      <p class="visually-hidden" role="status" aria-live="polite" id="dr-status"></p>
    </div>
    <div class="dr-slider" data-mode="slider">
      <button type="button" class="dr-arrow dr-prev" aria-label="Previous doctors" hidden>...</button>
      <ul class="dr-track" role="list">
        <li class="dr-card" data-department="dental-health" data-doctor-slug="mohammed-salim-khan" data-on-duty-today="true">
          <div class="dr-photo"><picture>...</picture></div>
          <div class="dr-body">
            <h3 class="dr-name">Dr. Mohammed Salim Khan</h3>
            <p class="dr-dept">Dental Health</p>
            <p class="dr-qual">...</p>
            <div class="dr-schedule"><span class="dr-schedule-label">Today's schedule</span>
              <p class="dr-times"><bdi dir="ltr">10 PM – 2 AM</bdi> (+1 day)</p>
              <p class="dr-disclaimer">...</p></div>
            <p class="dr-note">...</p>                      <!-- only when not empty -->
            <div class="dr-actions"><a class="dr-btn dr-btn-outline" ...>More details</a><a class="dr-btn dr-btn-primary" ...>Enquire <svg aria-hidden/></a></div>
          </div>
        </li>
      </ul>
      <button type="button" class="dr-arrow dr-next" aria-label="Next doctors" hidden>...</button>
    </div>
    <p class="dr-empty" hidden>No doctors match your filters.</p>
    <button type="button" class="dr-viewall" aria-expanded="false" hidden>View all</button>
  </div>
</section>
```
Data attributes: `data-department`, `data-doctor-slug`, `data-on-duty-today`, `data-mode` (`slider|grid`).

## 14. Admin
- `DoctorAdmin`: `list_display` (photo thumbnail, name, department, `is_published`, `sort_order`), `list_editable` (`is_published`, `sort_order`), `list_filter` (department, `is_published`), `search_fields` (names EN/AR, slug), `prepopulated_fields` slug, EN and AR fields side by side, `DoctorScheduleSlotInline` (TabularInline: Period, Day, Type, Start, End, Note EN/AR, Order; ordered by period, week order, `sort_order`; a day is marked off by choosing Type "Off" and leaving times empty).
- Actions: "Copy this day's slots to other days" (intermediate page choosing target days) and "Copy regular schedule into a period" (choose period; starting point).
- `ScheduleOverrideAdmin`: `list_display` (dates, scope = "All doctors" or names, mode, note), default filter hides expired overrides (custom `SimpleListFilter` with "Upcoming (default) / Expired / All"), `filter_horizontal` for doctors, `ScheduleOverrideSlotInline`. Entering "2-3 doctors change on these dates" is one form: dates, pick doctors in the dual list (or tick "All doctors"), mode and note. Warnings (not errors): range longer than 60 days; overlapping overrides for the same doctor and date.
- `DepartmentAdmin` (`list_editable` order, active), `SchedulePeriodAdmin`, `DoctorsSettingsAdmin` (no add/delete).
- Prefer unpublish over delete: bulk delete removed; delete for superusers only. Staff group "Clinic editors" gets add/change/view on these models, no delete.

## 15. Rendering, cache, resilience
- Cold-cache queries (at most 5 data queries): (1) published doctors with `select_related('department')`; (2) all slots for those doctors with `select_related('period')` (period data comes from this join, so no separate period query; periods without slots do not matter); (3) upcoming overrides (`date_to >= schedule_date`, active); (4) their doctors M2M prefetch; (5) their slots prefetch. The singleton `DoctorsSettings` and `default_whatsapp()` use their own caches (`doctors_settings` and the section cache) and add at most 2 queries on a fully cold cache; the 5-query budget refers to the section data (open question 8).
- Cache: Django cache, default LocMemCache (a shared backend such as Redis is recommended in production), timeout 3600 s. The cache holds **raw data per language** (`doctors_raw:<lang>`: doctors, slots, periods, overrides as plain dataclasses), never the resolved schedule. The resolver runs at render time with the schedule date, so a cached value can never serve yesterday's schedule. If the page is ever full-page cached, the cache must expire at the next rollover moment (Riyadh midnight plus rollover) or vary by schedule date.
- Invalidation: post_save/post_delete on `Doctor`, `Department`, `DoctorScheduleSlot`, `SchedulePeriod`, `ScheduleOverride`, `ScheduleOverrideSlot`, `DoctorsSettings`, and `InfoSlot` (default number) delete the raw keys for both languages.
- Failure: `DatabaseError` is logged and the section is omitted; no published doctors omits the section; the rest of the page renders.

## 16. SEO and accessibility
- One H2 per section, one H3 per doctor name; cards in a `ul/li`; section `id="doctors"` with `aria-labelledby`.
- All published doctors are in the initial HTML (including those outside the visible slider area).
- Photos: descriptive alt, explicit `width`/`height`, 4:5 aspect ratio box (no CLS), first row eager, rest lazy, AVIF/WebP/JPEG `srcset`/`sizes`.
- Chips are buttons with `aria-pressed`; toggle is a labelled checkbox; live region announces counts; arrows labelled; keyboard: Tab order follows the DOM; slider arrows reachable; Enter/Space on buttons.
- Contrast AA: green department text `#0b8a6a` on white is 4.3:1, so use `#08795c` (5.4:1); disclaimer muted text at least 4.5:1; tap targets at least 48px (chips 44px high with 48px hit area via padding).
- Local SEO: the subtitle and the card department text carry the keywords ("doctors", specialities); the detail pages (later) add Makkah in titles.

## 17. Acceptance criteria
- [ ] An admin can add, edit, unpublish and reorder a doctor, and edit regular schedules, seasonal periods and overrides; changes appear without a code change.
- [ ] One override changes the duty of several doctors for a date range; a clinic-wide holiday needs one record.
- [ ] The card shows only photo, "Dr." + name, department, qualification, Today's schedule with the disclaimer, and the display note when not empty.
- [ ] Split and overnight duty display correctly; invalid or overlapping slots (including across midnight and across Sunday to Monday) are rejected in admin.
- [ ] Resolution order is override, then period, then regular, and matches the test cases in section 18.
- [ ] The rollover setting changes which day the card, the toggle and the detail-page highlight use.
- [ ] "On duty today" counts split and overnight doctors and combines with the department filter.
- [ ] Unpublished doctors appear nowhere (card, detail URL 404, sitemap, JSON-LD).
- [ ] The department filter works; chips and cards animate on hover with the single brand colour; movements are small; there is no `prefers-reduced-motion` override.
- [ ] "View all" shows every (filtered) doctor in a wrapped grid with no horizontal scroll; "Show less" restores the slider.
- [ ] "Enquire" opens WhatsApp with the doctor-specific message in the active language; "More details" behaves the same until the detail-pages flag is on.
- [ ] The Arabic page is fully mirrored, with Arabic digits, times and weekday names.
- [ ] All published doctors are in the initial HTML; with JS disabled the cards are visible in a scrollable row and the controls are hidden.
- [ ] Keyboard and screen-reader pass; CLS 0; Lighthouse accessibility >= 95 on `/` and `/ar/`.
- [ ] At most 5 data queries on a cold cache, 0 on a warm one (section 15).
- [ ] No `prefers-reduced-motion` anywhere in `doctors.css`; script under 4 KB.

## 18. Resolver test cases (pure unit tests, `landingpage/test_schedule.py`)
Fixtures: Doctor A has a regular schedule; D = date; rollover as stated.
| # | Case | Expected |
|---|---|---|
| 1 | Regular working day (Sun 9 AM-1 PM) | WORKING, "9 AM – 1 PM" |
| 2 | Split duty (Mon 9-1 and 5-9) | WORKING, two ranges in `sort_order` |
| 3 | Overnight shift: Fri 10 PM-2 AM, Sat 9 AM-1 PM; now = Sat 00:30, rollover 04:00 | schedule date = Fri, WORKING "10 PM – 2 AM (+1 day)" |
| 4 | Same data, rollover 00:00 | schedule date = Sat, WORKING "9 AM – 1 PM" |
| 5 | Off day with note ("On leave until 20 Dec" via regular off row) | OFF, note shown; without note "Off today" |
| 6 | Doctor has a regular schedule but no row for the weekday | NOT_SCHEDULED |
| 7 | Doctor has no rows at all | UNKNOWN |
| 8 | Period beats regular (active period with slots for the weekday) | WORKING with the period's times, source `period` |
| 9 | Active period, doctor has no slots in it | regular schedule used (source `regular`) |
| 10 | Active period, doctor has period slots but none for the weekday | NOT_SCHEDULED, no fallback to regular |
| 11 | Override (custom hours) beats period | WORKING with override times, note shown |
| 12 | All-doctors holiday override | OFF for every doctor, including a doctor with no schedule |
| 13 | Doctor-specific override vs all-doctors override on the same date | doctor-specific wins |
| 14 | Inactive period or override | ignored |
| 15 | Override date boundaries (`date_from` and `date_to` inclusive; day after is regular) | boundary dates apply, next day does not |
| 16 | Slot validation: Fri 10 PM-2 AM vs Sat 1 AM-5 AM | rejected; Fri 10 PM-2 AM vs Sat 2 AM-5 AM accepted; end == start rejected; more than 3 working slots rejected; off + working on one day rejected; Sunday 10 PM-2 AM vs Monday 1 AM-5 AM rejected (week wrap) |
| 17 | Formatting | EN "9 AM", "12 PM", "12 AM", "9:30 AM"; AR "٩ ص – ١ م" and "(+١ يوم)" |
Plus integration tests: WhatsApp URLs (EN/AR samples above, special characters), number resolution (own, default, none hides Enquire), `detail_pages_enabled` switch, cache invalidation per model, query count, DB-error fallback, unpublished doctor absent from HTML and sitemap.

## 19. Out of scope
Doctor detail page implementation, online booking, live "on duty right now" indicator, automatic Ramadan date detection from the Hijri calendar, patient reviews, payments.

## 20. Open questions
1. One department per doctor (this spec) or several (many-to-many, chips then match any)?
2. First day of the week for tables (default Saturday)?
3. Default rollover time (00:00) and who changes it for Ramadan (staff edit `DoctorsSettings`; or tie it to the active period)?
4. Doctor with period slots but no row for a weekday: "not scheduled" (this spec) or fall back to regular?
5. Doctor with no slots in the active period keeps the regular schedule (this spec): confirm.
6. A page left open past rollover: stale until reload (default) or a tiny JS refresh at the rollover moment?
7. Is a live "on duty now" indicator wanted later?
8. Is the 5-query budget meant to include the settings singleton and the default-number lookup?
9. May periods overlap (this spec forbids it)? Is a priority field wanted instead?
10. Show the registration/licence number on the detail page, and in JSON-LD?
11. Photo specs: confirm 4:5 portrait, 1200x1500 recommended.
12. Where is the "Safa Docs" photo folder, and are the file names or slugs usable for matching?
13. Arabic wording, doctor name transliterations and digit style (Arabic-Indic) review by a native speaker.
14. Per-doctor WhatsApp numbers: are any doctors going to have their own?
15. Detail page URLs: `/doctors/<slug>/` and `/ar/doctors/<slug>/` (this spec) or an Arabic slug?
16. Should the home card also offer a "View weekly schedule" link (default: no)?
17. Should "Enquire" show when the doctor is OFF today (this spec: yes, the visitor can still book another day)?
